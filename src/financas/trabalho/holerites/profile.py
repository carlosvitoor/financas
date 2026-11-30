"""Perfil de folha: salário, hora, DSR e IR, vindos de settings ou dos holerites."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from financas.core.errors import MissingDataError, SourceUnavailableError
from financas.settings import PayrollSettings
from financas.trabalho.holerites.models import Payslip
from financas.trabalho.holerites.repository import PayslipRepository

BANK_PREFIX = "BANCO DE HORAS"
DSR_PREFIX = "DESCANSO SEMANAL"


@dataclass(frozen=True)
class PayrollProfile:
    salary: Decimal
    hours_divisor: int
    dsr_ratio: Decimal  # 0.204 = 20,4% por cima do banco
    ir_rate: Decimal  # 0.275 = faixa de 27,5%
    provenance: dict[str, str] = field(default_factory=dict)

    @property
    def hourly_rate(self) -> Decimal:
        return self.salary / self.hours_divisor

    @property
    def net_ratio(self) -> Decimal:
        """Fração que sobra do bruto de verbas extras (INSS já no teto)."""
        return Decimal(1) - self.ir_rate


class PayrollProfileProvider:
    """Configuração explícita tem prioridade; senão, deriva dos holerites."""

    def __init__(self, settings: PayrollSettings, payslips: PayslipRepository) -> None:
        self._settings = settings
        self._payslips = payslips

    def current(self) -> PayrollProfile:
        payslips = self._load_payslips()
        provenance: dict[str, str] = {}
        salary = self._settings.salary
        if salary is None:
            salary = self._latest_salary(payslips, provenance)
        dsr = (
            self._settings.dsr_pct / 100
            if self._settings.dsr_pct is not None
            else self._dsr_ratio(payslips, provenance)
        )
        ir = self._settings.ir_pct / 100 if self._settings.ir_pct is not None else self._ir_rate(payslips, provenance)
        return PayrollProfile(salary, self._settings.hours_divisor, dsr, ir, provenance)

    def _load_payslips(self) -> list[Payslip]:
        try:
            return self._payslips.all()[0]
        except SourceUnavailableError:
            return []  # sem pasta de holerites: só vale o que estiver em settings

    @staticmethod
    def _latest_salary(payslips: list[Payslip], provenance: dict[str, str]) -> Decimal:
        with_salary = [p for p in payslips if p.base_salary]
        if not with_salary:
            raise MissingDataError(
                "Não encontrei o salário. Coloque holerites na pasta configurada ou informe "
                '"payroll.salary" em config/settings.json.'
            )
        latest = with_salary[-1]
        provenance["salary"] = f"holerite {latest.competence}"
        return latest.base_salary  # type: ignore[return-value]

    @staticmethod
    def _dsr_ratio(payslips: list[Payslip], provenance: dict[str, str]) -> Decimal:
        with_bank = [p for p in payslips if p.earning(BANK_PREFIX) > 0]
        bank = sum((p.earning(BANK_PREFIX) for p in with_bank), Decimal(0))
        if bank == 0:
            return Decimal("0.204")  # média histórica, usada só sem holerites com banco
        provenance["dsr"] = f"{len(with_bank)} holerites com banco de horas"
        dsr = sum((p.earning(DSR_PREFIX) for p in with_bank), Decimal(0))
        return (dsr / bank).quantize(Decimal("0.0001"))

    @staticmethod
    def _ir_rate(payslips: list[Payslip], provenance: dict[str, str]) -> Decimal:
        with_bracket = [p for p in payslips if p.earning(BANK_PREFIX) > 0 and p.ir_bracket_pct]
        if not with_bracket:
            return Decimal("0.275")
        latest = with_bracket[-1]
        provenance["ir"] = f"faixa de IR do holerite {latest.competence}"
        return latest.ir_bracket_pct / 100  # type: ignore[operator]
