"""Caso de uso da Rescisão: holerites + banco de horas ainda não pago + saldo do FGTS."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from financas.core.errors import AppError, MissingDataError
from financas.core.payroll import BusinessCalendar
from financas.trabalho.holerites.api import PayslipRepository
from financas.trabalho.rescisao.domain import Fgts, Termination, build_termination
from financas.trabalho.salario.api import require_basis


class RescisaoService:
    def __init__(  # noqa: PLR0913 - cada fonte entra por um parâmetro
        self,
        payslips: PayslipRepository,
        calendar: BusinessCalendar,
        bank_unpaid: Callable[[], Decimal],
        fgts: Callable[[], Fgts],
        today: date,
        hours_divisor: int,
    ) -> None:
        self._payslips = payslips
        self._calendar = calendar
        self._bank_unpaid = bank_unpaid
        self._fgts = fgts
        self._today = today
        self._hours_divisor = hours_divisor

    def simulate(self) -> Termination:
        docs = self._payslips.documents()
        basis = require_basis(docs, self._today.year)
        warnings = []
        try:
            bank = self._bank_unpaid()
        except AppError as error:
            bank = Decimal(0)
            warnings.append(f"Banco de horas fora da conta: {error.message}")
        try:
            fgts = self._fgts()
        except AppError as error:
            fgts = Fgts(Decimal(0), Decimal(0))
            warnings.append(f"FGTS fora da conta: {error.message}")
        result = build_termination(docs, basis, fgts, bank, self._calendar, self._today, self._hours_divisor)
        if result is None:
            raise MissingDataError("Nenhum holerite de salário encontrado. Coloque os PDFs na pasta de holerites.")
        result.warnings[:0] = warnings
        return result
