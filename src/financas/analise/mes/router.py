from __future__ import annotations

import datetime as dt
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.mes.service import COMING, ENTRADA, HAPPENED, SAIDA, build
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/mes", tags=["mes"])


class EventOut(BaseModel):
    day: dt.date
    direction: str  # entrada | saida
    label: str
    amount: float
    kind: str  # salario | 13 | banco_horas | conta | conta_fixa | fatura
    status: str  # confirmado | estimado | previsto | pelo menos
    detail: str
    bill: bool  # conta a pagar do mês (despesa fixa ou fatura)


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class BalanceDayOut(BaseModel):
    day: dt.date
    balance: float


class MonthOut(BaseModel):
    today: dt.date
    first: dt.date
    last: dt.date
    statement_until: dt.date | None  # o extrato vai até aqui; depois disso, o que passou é estimado
    start_balance: float | None  # saldo no começo do mês
    today_balance: float | None  # saldo no fim de hoje
    end_balance: float | None  # saldo no último dia do mês
    lowest: float | None  # menor saldo de hoje até o fim do mês
    lowest_day: dt.date | None
    came_in: float  # já entrou (confirmado ou estimado pela data)
    went_out: float  # já saiu
    to_come_in: float  # ainda vai entrar neste mês
    to_go_out: float  # ainda vai sair neste mês
    events: list[EventOut]  # só os do mês
    balance: list[BalanceDayOut]  # um por dia do mês
    card_subscriptions: int  # despesas fixas no cartão (já dentro das faturas)
    insights: list[InsightOut]
    warnings: list[str]


@router.get("/resumo", response_model=MonthOut)
def summary(ctx: AppContext = Depends(get_context)) -> MonthOut:
    v = build(ctx, date.today())
    ahead = [(d, b) for d, b in v.balance_by_day if d >= v.today]
    low = min(ahead, key=lambda x: x[1]) if ahead else None
    today = v.balance_on(v.today)
    return MonthOut(
        today=v.today,
        first=v.first,
        last=v.last,
        statement_until=v.statement_until,
        start_balance=float(v.start_balance) if v.start_balance is not None else None,
        today_balance=float(today) if today is not None else None,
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
