from __future__ import annotations

from decimal import Decimal

from financas.core.money import to_float
from financas.trabalho.fgts.domain import FgtsReport, InformedBalance, annual
from financas.trabalho.fgts.schemas import DepositOut, FgtsOut, InformedOut


def present_fgts(report: FgtsReport) -> FgtsOut:
    actual = [d for d in report.deposits if not d.projected]

    def informed(b: InformedBalance) -> InformedOut:
        deposited = sum((d.amount for d in report.deposits if d.due <= b.day), Decimal(0))
        return InformedOut(
            date=b.day, balance=to_float(b.balance), deposited=to_float(deposited), gain=to_float(b.balance - deposited)
        )

    rate = report.monthly_rate
    return FgtsOut(
        today=report.today,
        year=report.year,
        anchor=informed(report.anchor) if report.anchor else None,
        estimate_today=to_float(report.estimate_today),
        estimate_year_end=to_float(report.estimate_year_end),
        pending_after_year=to_float(report.pending_after_year),
        deposited_total=to_float(sum((d.amount for d in actual), Decimal(0))),
        deposited_in_year=to_float(
            sum((d.amount for d in actual if d.competence.startswith(f"{report.year}-")), Decimal(0))
        ),
        regular_deposit=to_float(report.regular_deposit) if report.regular_deposit is not None else None,
        monthly_rate_pct=float(round(rate * 100, 3)) if rate is not None else None,
        annual_rate_pct=float(round(annual(rate) * 100, 2)) if rate is not None else None,
        fine_estimate=to_float(report.estimate_today * Decimal("0.4")),
        deposits=[
            DepositOut(
                competence=d.competence,
                due=d.due,
                amount=to_float(d.amount),
                parts={k: to_float(v) for k, v in d.parts},
                projected=d.projected,
            )
            for d in report.deposits
        ],
        informed=[informed(b) for b in report.informed],
        warnings=report.warnings,
    )
