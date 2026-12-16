"""Converte o relatório de salário no formato da API."""

from __future__ import annotations

from decimal import Decimal

from financas.core.money import to_float
from financas.trabalho.salario.domain import Category, SalaryReport
from financas.trabalho.salario.schemas import (
    CategoryOut,
    EntryOut,
    FixedMonthOut,
    KpisOut,
    MonthOut,
    SalaryChangeOut,
    SalaryOut,
    VacationOut,
)

LABELS = {
    Category.SALARIO: "Salário",
    Category.BANCO: "Banco de horas",
    Category.DECIMO: "13º salário",
    Category.FERIAS: "Férias",
    Category.PLR: "PLR",
    Category.OUTROS: "Outros",
}


def present_salary(report: SalaryReport, years: list[int], hours_divisor: int) -> SalaryOut:
    today, entries = report.today, report.entries
    received = sum((e.net for e in entries if not e.projected and e.day <= today), Decimal(0))
    to_receive = sum((e.net for e in entries if e.day > today), Decimal(0))
    total = sum((e.net for e in entries), Decimal(0))
    basis = report.basis

    months = []
    for month in range(1, 13):
        items = [e for e in entries if e.day.month == month]
        actual = {
            c.value: to_float(sum((e.net for e in items if e.category is c and not e.projected), Decimal(0)))
            for c in Category
        }
        projected = {
            c.value: to_float(sum((e.net for e in items if e.category is c and e.projected), Decimal(0)))
            for c in Category
        }
        months.append(
            MonthOut(
                month=f"{report.year}-{month:02d}",
                actual=round(sum(actual.values()), 2),
                projected=round(sum(projected.values()), 2),
                by_category=actual,
                projected_by_category=projected,
            )
        )

    changes = []
    previous = None
    for competence, salary in report.salary_changes:
        pct = float(round((salary / previous - 1) * 100, 2)) if previous else None
        changes.append(
            SalaryChangeOut(
                competence=competence,
                salary=to_float(salary),
                previous=to_float(previous) if previous else None,
                pct=pct,
            )
        )
        previous = salary

    v = report.vacation
    return SalaryOut(
        year=report.year,
        today=today,
        years=years,
        kpis=KpisOut(
            received=to_float(received),
            to_receive=to_float(to_receive),
            year_total=to_float(total),
            salary=to_float(basis.salary) if basis else None,
            hourly_rate=to_float(basis.salary / hours_divisor) if basis else None,
            fixed_month=FixedMonthOut(
                advance=to_float(basis.advance),
                folha=to_float(basis.folha_net()),
                total=to_float(basis.advance + basis.folha_net()),
            )
            if basis
            else None,
        ),
        categories=[
            CategoryOut(
                id=c.value,
                label=LABELS[c],
                actual=to_float(sum((e.net for e in entries if e.category is c and not e.projected), Decimal(0))),
                projected=to_float(sum((e.net for e in entries if e.category is c and e.projected), Decimal(0))),
            )
            for c in Category
        ],
        months=months,
        entries=[
            EntryOut(
                day=e.day,
                category=e.category.value,
                label=e.label,
                net=to_float(e.net),
                projected=e.projected,
                detail=e.detail,
            )
            for e in entries
        ],
        salary_changes=changes,
        taxes={k: to_float(v_) for k, v_ in report.taxes.items()},
        vacation=VacationOut(
            paid_on=v.paid_on,
            net=to_float(v.net),
            leave_start=v.leave_start,
            leave_end=v.leave_end,
            next_right=v.next_right,
            deadline=v.deadline,
        ),
        thirteenth_note=report.thirteenth_note,
        assumptions=report.assumptions,
        warnings=report.warnings,
    )
