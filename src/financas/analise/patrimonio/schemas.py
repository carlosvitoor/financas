"""Formato da API: o que a tela recebe e envia."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel

D = Decimal


class FlowOut(BaseModel):
    day: dt.date
    label: str
    amount: float


class EventOut(BaseModel):
    day: dt.date
    label: str
    amount: float
    kind: str
    detail: str


class CycleOut(BaseModel):
    start: dt.date
    end: dt.date
    current: bool  # o período em que estamos (começa antes do próximo adiantamento)
    opening: float  # saldo da conta que já estava lá
    income: float  # adiantamento + folha
    bills: float  # faturas + contas fixas
    cards: float
    fixed: float
    from_previous: float
    to_next: float
    keep: float  # segurar do adiantamento para as contas depois da folha
    withdraw: float
    room: float  # teto para o dia a dia
    days: int
    extras_total: float
    savings_end: float
    salary: list[EventOut]
    extras: list[EventOut]
    bill_list: list[EventOut]
    withdrawals: list[EventOut]


class OpenBillOut(BaseModel):
    card: str
    bank: str
    due: dt.date
    closing: dt.date | None
    certain: float
    informed: float | None
    informed_day: dt.date | None


class OpenBillIn(BaseModel):
    card: str
    value: float | None = None  # vazio = apagar


class SummaryOut(BaseModel):
    today: dt.date
    account: float | None
    account_day: dt.date | None
    savings: float | None
    savings_informed: float | None
    savings_informed_day: dt.date | None
    savings_moves: list[FlowOut]
    fgts: float | None
    liquid: float | None
    total: float | None
    until: dt.date | None
    normal_salary: float
    open_bills: list[OpenBillOut]
    cycles: list[CycleOut]
    withdraw_total: float
    problems: list[str]


class SavingsIn(BaseModel):
    value: float
    day: dt.date | None = None


class SavedOut(BaseModel):
    message: str
