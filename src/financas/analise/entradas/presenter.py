from __future__ import annotations

from decimal import Decimal

from financas.analise.entradas.schemas import BestMonthOut, IncomeOut, KpisOut, MonthOut, SourceOut
from financas.analise.entradas.service import IncomeReport

D = Decimal


def _f(value: Decimal) -> float:
    return float(round(value, 2))


def present_income(report: IncomeReport) -> IncomeOut:
    months = report.months
    totals = {m.month: sum(m.actual.values(), D(0)) + sum(m.projected.values(), D(0)) for m in months}
    year_total = sum(totals.values(), D(0))
    with_income = [m for m in months if totals[m.month] != 0]
    best = max(with_income, key=lambda m: totals[m.month], default=None)
    regular = sum((m.actual.get("salario", D(0)) + m.projected.get("salario", D(0)) for m in months), D(0))

    sources = []
    for source_id, label, href in report.categories:
        actual = sum((m.actual.get(source_id, D(0)) for m in months), D(0))
        projected = sum((m.projected.get(source_id, D(0)) for m in months), D(0))
        if actual or projected:
            sources.append(SourceOut(id=source_id, label=label, href=href, actual=_f(actual), projected=_f(projected)))

    return IncomeOut(
        year=report.year,
        years=report.years,
        today=report.today,
        kpis=KpisOut(
            total=_f(year_total),
            received=_f(report.received_until_today),
            to_receive=_f(year_total - report.received_until_today),
            monthly_avg=_f(year_total / len(with_income)) if with_income else 0.0,
            best_month=BestMonthOut(month=best.month, total=_f(totals[best.month])) if best else None,
            extra_share_pct=float(round((year_total - regular) / year_total * 100, 1)) if year_total > 0 else None,
        ),
        sources=sources,
        months=[
            MonthOut(
                month=m.month,
                actual=_f(sum(m.actual.values(), D(0))),
                projected=_f(sum(m.projected.values(), D(0))),
                values={k: _f(v) for k, v in m.actual.items()},
                projected_values={k: _f(v) for k, v in m.projected.items()},
            )
            for m in months
        ],
        warnings=report.warnings,
        notes=report.notes,
    )
