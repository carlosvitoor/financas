"""Caso de uso de Férias: holerites + horas já guardadas no banco de horas."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal

from financas.core.errors import AppError, MissingDataError
from financas.core.payroll import BusinessCalendar
from financas.trabalho.ferias.domain import VacationPlan, build_plan
from financas.trabalho.holerites.api import PayslipRepository
from financas.trabalho.salario.api import require_basis


class FeriasService:
    def __init__(
        self,
        payslips: PayslipRepository,
        calendar: BusinessCalendar,
        bank_payments: Callable[[], Sequence[tuple[str, Decimal]]],
        today: date,
        hours_divisor: int,
    ) -> None:
        self._payslips = payslips
        self._calendar = calendar
        self._bank_payments = bank_payments
        self._today = today
        self._hours_divisor = hours_divisor

    def plan(self, start: date | None = None) -> VacationPlan:
        docs = self._payslips.documents()
        basis = require_basis(docs, self._today.year)
        warnings = []
        try:
            bank = list(self._bank_payments())
        except AppError as error:
            bank = []
            warnings.append(f"Banco de horas fora da média: {error.message}")
        plan = build_plan(docs, basis, bank, self._calendar, self._today, self._hours_divisor, start)
        if plan is None:
            raise MissingDataError(
                "Nenhum recibo de férias encontrado. Coloque o último recibo de férias na pasta de holerites: "
                "é dele que sai o período aquisitivo."
            )
        plan.warnings[:0] = warnings
        return plan
