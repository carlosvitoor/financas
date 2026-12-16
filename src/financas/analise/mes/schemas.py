"""Formato da API: o que a tela recebe e envia."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel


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
    month: str  # "AAAA-MM" mostrado
    months: list[str]  # meses que dá para ver, do primeiro ao último com algo contratado
    future: bool  # mês que ainda vai chegar: sem saldo, só o que já está contratado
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
