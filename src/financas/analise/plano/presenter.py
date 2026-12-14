from __future__ import annotations

from datetime import date

from financas.analise.plano.domain import Transfer
from financas.analise.plano.schemas import PlanMonthOut, PlanoOut, SpendOut, TransferOut
from financas.analise.plano.service import PlanReport
from financas.core.money import to_float


def _status(t: Transfer, today: date) -> str:
    return "feito" if t.day < today else ("hoje" if t.day == today else "proximo")


def present_plano(r: PlanReport) -> PlanoOut:
    out, running = [], 0.0
    for m in r.plan.months:
        running += to_float(m.goal)
        cash, fgts = r.plan.savings_end(m.competence), r.plan.fgts.get(m.competence)
        out.append(
            PlanMonthOut(
                competence=m.competence,
                salary=to_float(m.salary),
                fixed=to_float(m.fixed),
                parcels=to_float(m.parcels),
                daily=to_float(m.daily),
                leftover=to_float(m.leftover),
                goal=to_float(m.goal),
                transfers=[
                    TransferOut(
                        day=t.day,
                        label=t.label,
                        amount=to_float(t.amount),
                        estimate=t.estimate,
                        status=_status(t, r.today),
                    )
                    for t in m.transfers
                ],
                saved=to_float(m.saved) if m.saved is not None else None,
                read_until=m.read_until,
                benefit=[SpendOut(label=k, amount=to_float(v)) for k, v in r.benefit.get(m.competence, [])],
                accumulated=round(running, 2),
                savings_end=to_float(cash) if cash is not None else None,
                fgts_end=to_float(fgts) if fgts is not None else None,
                home_total=to_float((cash or 0) + (fgts or 0)) if cash is not None or fgts is not None else None,
            )
        )
    return PlanoOut(
        today=r.today,
        configured=r.plan.daily > 0,
        daily=to_float(r.plan.daily),
        total=to_float(r.plan.total),
        until=r.plan.months[-1].competence if r.plan.months else "",
        months=out,
        problems=r.problems,
    )
