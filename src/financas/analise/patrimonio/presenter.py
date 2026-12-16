"""Do resultado do serviço para o formato da API (schemas.py)."""

from __future__ import annotations

from decimal import Decimal

from financas.analise.patrimonio.cycles import Cycle, Event, Pay
from financas.analise.patrimonio.schemas import (
    CycleOut,
    EventOut,
    FlowOut,
    OpenBillOut,
    SummaryOut,
)
from financas.analise.patrimonio.service import Report
from financas.core.money import to_float

D = Decimal


def _events(events: list[Event]) -> list[EventOut]:
    return [EventOut(day=e.day, label=e.label, amount=to_float(e.amount), kind=e.kind, detail=e.detail) for e in events]


def _cycle(c: Cycle, first: bool) -> CycleOut:
    cards = -sum((b.amount for b in c.bills if b.kind == "fatura"), D(0))
    return CycleOut(
        start=c.start,
        end=c.end,
        current=first and not (c.salary and c.salary[0].pay is Pay.ADVANCE),
        opening=to_float(c.opening),
        income=to_float(c.income),
        bills=to_float(c.bills_total),
        cards=to_float(cards),
        fixed=to_float(c.bills_total - cards),
        from_previous=to_float(c.from_previous),
        to_next=to_float(c.to_next),
        keep=to_float(c.keep),
        withdraw=to_float(c.withdraw),
        room=to_float(c.room),
        days=(c.end - c.start).days + 1,
        extras_total=to_float(sum((e.amount for e in c.extras), D(0))),
        savings_end=to_float(c.savings_end),
        salary=_events(c.salary),
        extras=_events(c.extras),
        bill_list=_events(c.bills),
        withdrawals=_events(c.withdrawals),
    )


def present(r: Report) -> SummaryOut:
    liquid = (r.account or D(0)) + (r.savings or D(0)) if r.account is not None or r.savings is not None else None
    return SummaryOut(
        today=r.today,
        account=to_float(r.account),
        account_day=r.account_day,
        savings=to_float(r.savings),
        savings_informed=to_float(r.savings_informed.value),
        savings_informed_day=r.savings_informed.day,
        savings_moves=[FlowOut(day=f.day, label=f.label, amount=to_float(f.amount)) for f in r.savings_moves],
        fgts=to_float(r.fgts),
        liquid=to_float(liquid),
        total=to_float(liquid + (r.fgts or D(0))) if liquid is not None else None,
        until=r.until,
        normal_salary=to_float(r.normal_salary),
        open_bills=[
            OpenBillOut(
                card=b.card,
                bank=b.bank,
                due=b.due,
                closing=b.closing,
                certain=to_float(b.certain),
                informed=to_float(b.informed.value),
                informed_day=b.informed.day,
            )
            for b in r.open_bills
        ],
        cycles=[_cycle(c, i == 0) for i, c in enumerate(r.cycles)],
        withdraw_total=to_float(sum((c.withdraw for c in r.cycles), D(0))),
        problems=r.problems,
    )
