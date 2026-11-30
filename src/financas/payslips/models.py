"""Modelos de holerite, independentes do formato do arquivo."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum


class PayslipKind(str, Enum):
    """Tipo do documento, reconhecido pelo título do PDF (não pelo nome do arquivo)."""

    FOLHA = "folha"                # recibo de pagamento de salário (mensal)
    ADIANTAMENTO = "adiantamento"  # adiantamento quinzenal
    DECIMO_TERCEIRO = "13"         # 1ª ou 2ª parcela do 13º
    PLR = "plr"                    # participação nos lucros e resultados
    FERIAS = "ferias"              # recibo de férias (pago antes do gozo)
    OUTRO = "outro"


@dataclass(frozen=True)
class PayslipLine:
    code: str
    description: str
    reference: Decimal
    earning: Decimal
    deduction: Decimal


@dataclass(frozen=True)
class VacationInfo:
    """Datas do recibo de férias."""

    leave_start: date | None
    leave_end: date | None
    accrual_start: date | None  # período aquisitivo
    accrual_end: date | None


@dataclass(frozen=True)
class Payslip:
    competence: str  # "AAAA-MM"
    paid_on: date | None
    lines: tuple[PayslipLine, ...]
    base_salary: Decimal | None
    ir_bracket_pct: Decimal | None
    kind: PayslipKind = PayslipKind.FOLHA
    gross_total: Decimal | None = None      # "Total de Proventos" impresso no recibo
    deduction_total: Decimal | None = None  # "Total de Descontos"
    net_total: Decimal | None = None        # "Líquido"
    vacation: VacationInfo | None = None
    fgts_base: Decimal | None = None   # "B.Calc.FGTS" das incidências
    fgts: Decimal | None = None        # "FGTS do Mês": o depósito de 8% gerado por este recibo

    @property
    def net(self) -> Decimal:
        """Líquido do recibo (o impresso; se faltar, proventos menos descontos)."""
        if self.net_total is not None:
            return self.net_total
        return sum((l.earning - l.deduction for l in self.lines), Decimal(0))

    def earning(self, description_prefix: str) -> Decimal:
        """Soma dos proventos das linhas cuja descrição começa com o prefixo."""
        return sum((l.earning for l in self._match(description_prefix)), Decimal(0))

    def reference(self, description_prefix: str) -> Decimal:
        return sum((l.reference for l in self._match(description_prefix)), Decimal(0))

    def deduction(self, description_fragment: str) -> Decimal:
        return sum((l.deduction for l in self.lines if description_fragment in l.description), Decimal(0))

    def _match(self, prefix: str) -> list[PayslipLine]:
        prefix = prefix.upper()
        return [l for l in self.lines if l.description.upper().startswith(prefix)]
