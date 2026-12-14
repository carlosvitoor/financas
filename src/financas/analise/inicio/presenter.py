from __future__ import annotations

from financas.analise.inicio.schemas import (
    CashOut,
    EventOut,
    HomeGoalOut,
    InicioOut,
    PaidOut,
    PendingOut,
    SaveNowOut,
    SpendNowOut,
    StepOut,
)
from financas.analise.inicio.service import Home
from financas.core.money import to_float


def _home_total(plan, competence: str) -> float | None:
    cash, fgts = plan.savings_end(competence), plan.fgts.get(competence)
    if cash is None and fgts is None:
        return None
    return to_float((cash or 0) + (fgts or 0))


def present_inicio(h: Home) -> InicioOut:
    plan = h.plan.plan
    spend = None
    if h.period and plan.daily > 0:
        spend = SpendNowOut(
            start=h.period.start,
            end=h.period.end,
            upcoming=h.period.upcoming,
            budget=to_float(plan.daily),
            spent=to_float(h.spent),
            left=to_float(plan.daily - h.spent),
            read_until=h.spent_until,
            card=h.card,
            live_day=h.live_day,
        )
    save = None
    if h.month:
        nxt = next((t for t in h.month.transfers if t.day >= h.today), None)
        save = SaveNowOut(
            competence=h.month.competence,
            goal=to_float(h.month.goal),
            saved=to_float(h.month.saved) if h.month.saved is not None else None,
            next_day=nxt.day if nxt else None,
            next_label=nxt.label if nxt else None,
            next_amount=to_float(nxt.amount) if nxt else None,
        )
    home = None
    if plan.months:
        last = plan.months[-1].competence
        now = None if h.savings is None and h.fgts is None else to_float((h.savings or 0) + (h.fgts or 0))
        home = HomeGoalOut(
            now=now,
            savings=to_float(h.savings) if h.savings is not None else None,
            fgts=to_float(h.fgts) if h.fgts is not None else None,
            target=_home_total(plan, last),
            target_month=last,
        )
    return InicioOut(
        today=h.today,
        spend=spend,
        save=save,
        home=home,
        events=[
            EventOut(day=e.day, label=e.label.split(" · vence")[0], amount=to_float(e.amount), kind=e.kind)
            for e in h.events
        ],
        cash=CashOut(
            account=to_float(h.account),
            savings=to_float(h.savings) if h.savings is not None else None,
            steps=[
                StepOut(
                    day=st.flow.day,
                    label=st.flow.label,
                    amount=to_float(st.flow.amount),
                    regular=st.flow.regular,
                    detail=st.flow.detail,
                    fixed_id=st.flow.fixed_id,
                    paid=[PaidOut(competence=m, value=to_float(v)) for m, v in st.flow.paid],
                    payers=list(st.flow.payers),
                    save=to_float(st.save),
                    keep=to_float(st.keep),
                    withdraw=to_float(st.withdraw),
                    covers=list(st.covers),
                    top_up=to_float(st.top_up),
                    top_up_after=st.top_up_after,
                )
                for st in h.steps
            ],
        ),
        pending=[PendingOut(text=t, link=link) for t, link in h.pending],
    )
