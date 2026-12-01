from __future__ import annotations

from decimal import Decimal

from financas.trabalho.fgts.domain import FgtsReport, InformedBalance, annual
from financas.trabalho.fgts.schemas import DepositOut, FgtsOut, InformedOut


def _f(value: Decimal) -> float:
    return float(round(value, 2))


def present_fgts(report: FgtsReport) -> FgtsOut:
    actual = [d for d in report.deposits if not d.projected]

    def informed(b: InformedBalance) -> InformedOut:
        deposited = sum((d.amount for d in report.deposits if d.due <= b.day), Decimal(0))
        return InformedOut(date=b.day, balance=_f(b.balance), deposited=_f(deposited), gain=_f(b.balance - deposited))

    rate = report.monthly_rate
    return FgtsOut(
        today=report.today,
        year=report.year,
        anchor=informed(report.anchor) if report.anchor else None,
        estimate_today=_f(report.estimate_today),
        estimate_year_end=_f(report.estimate_year_end),
        pending_after_year=_f(report.pending_after_year),
        deposited_total=_f(sum((d.amount for d in actual), Decimal(0))),
        deposited_in_year=_f(sum((d.amount for d in actual if d.competence.startswith(f"{report.year}-")), Decimal(0))),
        regular_deposit=_f(report.regular_deposit) if report.regular_deposit is not None else None,
        monthly_rate_pct=float(round(rate * 100, 3)) if rate is not None else None,
        annual_rate_pct=float(round(annual(rate) * 100, 2)) if rate is not None else None,
        fine_estimate=_f(report.estimate_today * Decimal("0.4")),
        deposits=[
            DepositOut(
                competence=d.competence,
                due=d.due,
                amount=_f(d.amount),
                parts={k: _f(v) for k, v in d.parts},
                projected=d.projected,
            )
            for d in report.deposits
        ],
        informed=[informed(b) for b in report.informed],
        warnings=report.warnings,
    )
