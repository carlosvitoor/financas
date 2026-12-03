"""Caso de uso do painel de salário: junta holerites, regras de projeção e o banco de horas."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date

from financas.core.calendar import BrazilCalendar
from financas.core.errors import AppError, MissingDataError
from financas.trabalho.holerites.api import Copay, PayslipRepository
from financas.trabalho.salario.domain import (
    PAYROLL,
    BankPayment,
    Entry,
    SalaryReport,
    actual_entries,
    build_basis,
    cash_day,
    project,
    salary_changes,
    vacation_info,
    year_taxes,
)


class SalarioService:
    def __init__(  # noqa: PLR0913 - as peças vêm prontas do router
        self,
        payslips: PayslipRepository,
        calendar: BrazilCalendar,
        bank_payments: Callable[[], Sequence[BankPayment]],
        today: date,
        december_payday: int = 30,
        since: date | None = None,
        copays: Callable[[], Sequence[Copay]] = list,
    ) -> None:
        self._copays = copays  # coparticipação médica: sai da folha da mesma competência
        self._payslips = payslips
        self._calendar = calendar
        self._bank_payments = bank_payments
        self._today = today
        self._december_payday = december_payday
        # Começo dos dados: os pagamentos de antes não aparecem, mas todos os holerites continuam
        # sendo a base do cálculo (13º, férias e médias dependem do ano inteiro).
        self._since = since

    def _minus_copays(self, entries: list[Entry]) -> list[Entry]:
        """Folha prevista menos a coparticipação médica da mesma competência (o holerite real já traz o desconto)."""
        by_month = {c.competence: c for c in self._copays()}
        out = []
        for e in entries:
            copay = by_month.get(f"{e.day:%Y-%m}")
            if e.projected and e.label == PAYROLL and copay:
                month = f"{copay.competence[5:]}/{copay.competence[:4]}"
                value = f"{copay.total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                detail = f"{e.detail}; menos a coparticipação médica de {month} (R$ {value})"
                out.append(replace(e, net=e.net - copay.total, detail=detail))
                continue
            out.append(e)
        return out

    def years(self) -> list[int]:
        docs = self._payslips.documents()
        years = {cash_day(p, self._calendar, self._december_payday).year for p in docs}
        return sorted(years | {self._today.year})

    def report(self, year: int | None = None) -> SalaryReport:
        report = self._report(year)
        report.entries = self._minus_copays(report.entries)
        if self._since:
            report.entries = [e for e in report.entries if e.day >= self._since]
        return report

    def _report(self, year: int | None = None) -> SalaryReport:
        docs = self._payslips.documents()
        if not docs:
            raise MissingDataError("Nenhum holerite encontrado. Coloque os PDFs na pasta de holerites.")
        year = year or self._today.year
        cal, dec = self._calendar, self._december_payday
        actual = [e for e in actual_entries(docs, cal, dec) if e.day.year == year]
        basis = build_basis(docs, year)
        report = SalaryReport(
            year=year,
            today=self._today,
            entries=actual,
            basis=basis,
            salary_changes=salary_changes(docs),
            taxes=year_taxes(docs, year, cal, dec),
            vacation=vacation_info(docs),
        )
        if year != self._today.year:
            return report
        if basis is None:
            report.warnings.append("Sem folha mensal na pasta: não dá para projetar os próximos meses.")
            return report

        try:
            bank = list(self._bank_payments())
        except AppError as error:
            bank = []
            report.warnings.append(f"Banco de horas fora da projeção: {error.message}")
        projected, note = project(docs, actual, basis, year, self._today, cal, bank, dec)
        report.entries = sorted([*actual, *projected], key=lambda e: (e.day, e.category.value))
        report.thirteenth_note = note
        report.assumptions = [
            "Folhas previstas: salário-base atual, INSS do último holerite, IR pela tabela vigente e a mediana "
            "dos outros descontos das três últimas folhas (sem a coparticipação médica, que só entra pelo "
            "extrato dela, na folha da mesma competência).",
            "Banco de horas previsto: pagamentos que o módulo Banco de horas calcula no seu ritmo recente.",
            "13º: a média de variáveis (banco de horas, DSR, adicional noturno) segue a regra das médias "
            "de férias do seu recibo; a empresa pode arredondar diferente.",
            "PLR só é prevista quando caiu no mesmo mês do ano passado. Férias não são previstas.",
        ]
        return report
