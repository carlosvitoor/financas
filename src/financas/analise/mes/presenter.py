"""Do mês montado pelo serviço para o formato da API (schemas.py)."""

from __future__ import annotations

from financas.analise.mes.schemas import BalanceDayOut, EventOut, InsightOut, MonthOut
from financas.analise.mes.service import COMING, ENTRADA, HAPPENED, SAIDA, MonthView


def present(v: MonthView, wanted: str, available: list[str]) -> MonthOut:
    ahead = [(d, b) for d, b in v.balance_by_day if d >= v.today]
    low = min(ahead, key=lambda x: x[1]) if ahead else None
    today_balance = v.balance_on(v.today) if not v.future else None
    return MonthOut(
        today=v.today,
        month=wanted,
        months=available,
        future=v.future,
        first=v.first,
        last=v.last,
        statement_until=v.statement_until,
        start_balance=float(v.start_balance) if v.start_balance is not None else None,
        today_balance=float(today_balance) if today_balance is not None else None,
        end_balance=float(v.balance_by_day[-1][1]) if v.balance_by_day else None,
        lowest=float(low[1]) if low else None,
        lowest_day=low[0] if low else None,
        came_in=float(v.total(ENTRADA, HAPPENED)),
        went_out=float(v.total(SAIDA, HAPPENED)),
        to_come_in=float(v.total(ENTRADA, COMING)),
        to_go_out=float(v.total(SAIDA, COMING)),
        events=[
            EventOut(
                day=e.day,
                direction=e.direction,
                label=e.label,
                amount=float(e.amount),
                kind=e.kind,
                status=e.status,
                detail=e.detail,
                bill=e.bill,
            )
            for e in v.events
        ],
        balance=[BalanceDayOut(day=d, balance=float(b)) for d, b in v.balance_by_day],
        card_subscriptions=v.card_subscriptions,
        insights=[InsightOut(tone=i.tone, title=i.title, detail=i.detail) for i in v.insights],
        warnings=v.warnings,
    )
