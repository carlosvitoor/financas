"""Caso de uso do FGTS: holerites + saldo informado + previsão do banco de horas."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal

from financas.core import money
from financas.core.calendar import BrazilCalendar
from financas.core.errors import AppError, InvalidFileError, MissingDataError
from financas.trabalho.fgts.domain import FgtsReport, InformedBalance, build_report
from financas.trabalho.fgts.store import FgtsStore
from financas.trabalho.holerites.api import PayslipRepository
from financas.trabalho.salario.api import BankPayment, build_basis


class InvalidInputError(InvalidFileError):
    code = "invalid_input"


def parse_money(text: str) -> Decimal:
    """Saldo digitado na tela ("16.070,83", "16070.83"...); não pode ser negativo."""
    try:
        value = money.parse_money(text)
    except ValueError:
        raise InvalidInputError(f"Valor inválido: {text!r}. Use, por exemplo, 16.070,83.") from None
    if value < 0:
        raise InvalidInputError("O saldo não pode ser negativo.")
    return value


class FgtsService:
    def __init__(
        self,
        payslips: PayslipRepository,
        calendar: BrazilCalendar,
        store: FgtsStore,
        bank_payments: Callable[[], Sequence[BankPayment]],
        today: date,
    ) -> None:
        self._payslips = payslips
        self._calendar = calendar
        self._store = store
        self._bank_payments = bank_payments
        self._today = today

    def report(self) -> FgtsReport:
        docs = self._payslips.documents()
        if not any(p.fgts for p in docs):
            raise MissingDataError("Nenhum holerite com FGTS encontrado. Coloque os PDFs na pasta de holerites.")
        basis = build_basis(docs, self._today.year)
        warnings = []
        try:
            bank = list(self._bank_payments())
        except AppError as error:
            bank = []
            warnings.append(f"Banco de horas fora da previsão: {error.message}")
        report = build_report(docs, self._store.load(), basis, self._today, self._calendar, bank)
        report.warnings[:0] = warnings
        return report

    def inform(self, balance: str, day: date | None) -> FgtsReport:
        day = day or self._today
        if day > self._today:
            raise InvalidInputError("A data do saldo não pode ser no futuro.")
        self._store.save(InformedBalance(day, parse_money(balance)))
        return self.report()
