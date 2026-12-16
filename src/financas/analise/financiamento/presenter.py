from __future__ import annotations

from financas.analise.financiamento.domain import Run
from financas.analise.financiamento.schemas import FinanciamentoOut, PaidOut, RunOut, SimOut, TrackOut
from financas.analise.financiamento.service import Report
from financas.core.money import to_float


def _run(r: Run) -> RunOut:
    years = [to_float(r.balances[k - 1]) for k in range(12, len(r.balances) + 1, 12)]
    if len(r.balances) % 12:
        years.append(0.0)
    return RunOut(
        payment=to_float(r.payment),
        months=r.months,
        interest=to_float(r.interest),
        extra=to_float(r.extra),
        years=years,
    )


def present_financiamento(rep: Report) -> FinanciamentoOut:
    s, t, c = rep.sim, rep.track, rep.contract
    sim = (
        SimOut(
            amount=to_float(s.amount),
            rate_year=float(s.rate_year),
            term=s.term,
            yearly=to_float(s.yearly),
            fgts_every=s.fgts_every,
            fgts_amount=to_float(s.fgts_amount),
            base=_run(s.base),
            plan=_run(s.plan),
        )
        if s
        else None
    )
    track = (
        TrackOut(
            date=c.day,
            amount=to_float(c.amount),
            rate_year=float(c.rate_year),
            term=c.months,
            elapsed=t.elapsed,
            balance=to_float(t.balance),
            left_months=t.now.months - t.elapsed,
            cut=t.cut,
            saved=to_float(t.saved),
            paid=[PaidOut(date=p.day, amount=to_float(p.amount)) for p in rep.paid],
        )
        if t and c
        else None
    )
    return FinanciamentoOut(sim=sim, track=track, problems=rep.problems)
