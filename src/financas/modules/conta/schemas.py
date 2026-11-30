"""Formato da API da conta. Dinheiro em reais."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel


class StatementOut(BaseModel):
    file: str
    start: dt.date
    end: dt.date
    opening: float | None
    closing: float | None
    entries: int
    checked: bool          # saldos diários conferem


class MonthOut(BaseModel):
    month: str
    entrou: float          # tudo o que entrou na conta (como no extrato)
    saiu: float            # tudo o que saiu da conta
    balance_end: float | None  # saldo no fim do mês (ou no último dia lido)
    saidas: float          # saídas que contam como gasto
    entradas: float        # entradas que contam (fora salário)
    ignored: float
    projected: float       # saídas recorrentes previstas (meses sem extrato)
    by_category: dict[str, float]


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class CategoryOut(BaseModel):
    category: str
    direction: str
    total: float
    count: int


class IgnoredOut(BaseModel):
    reason: str
    total: float
    count: int


class CounterpartOut(BaseModel):
    key: str
    direction: str
    name: str
    kind: str
    count: int
    total: float
    category: str
    source: str            # "você" | "automática" | "—"
    last_day: dt.date


class MovementOut(BaseModel):
    day: dt.date
    kind: str
    name: str
    key: str
    direction: str
    amount: float          # com sinal: + entrou, - saiu
    category: str
    source: str
    reason: str
    by_amount: bool


class CategoryRowOut(BaseModel):
    category: str
    value: float
    average: float | None
    delta: float | None


class TopOut(BaseModel):
    name: str
    category: str
    count: int
    total: float


class PendingOut(BaseModel):
    name: str
    category: str
    expected: float


class GroupRowOut(BaseModel):
    label: str
    value: float
    count: int
    average: float | None = None   # média por mês (meses anteriores, na visão do mês; meses do ano, na anual)


class MonthDetailOut(BaseModel):
    month: str
    partial: bool                  # mês ainda não fechou no extrato
    last_day: dt.date              # último dia lido deste mês
    entrou: float
    saiu: float
    saidas: float
    entradas: float
    ignored: float
    salary: float                  # salário que caiu na conta no mês (não conta aqui; vem dos holerites)
    average_saidas: float | None   # média dos meses anteriores (até 6)
    previous: int                  # quantos meses entraram na média
    balance_end: float | None
    categories: list[CategoryRowOut]
    top: list[TopOut]
    pending: list[PendingOut]      # saídas fixas que ainda não apareceram neste mês
    insights: list[InsightOut]
    in_groups: list[GroupRowOut] = []    # de onde veio (soma = entrou)
    out_groups: list[GroupRowOut] = []   # para onde foi (soma = saiu)


class RecurringOut(BaseModel):
    name: str
    category: str
    monthly: float
    months: int


class SummaryOut(BaseModel):
    today: dt.date
    year: int
    years: list[int]
    statements: list[StatementOut]
    balance: float | None          # saldo no fim do último extrato
    balance_day: dt.date | None
    kpis: dict[str, float]
    months: list[MonthOut]
    insights: list[InsightOut]
    categories: list[CategoryOut]
    ignored: list[IgnoredOut]
    recurring: list[RecurringOut]
    month: str | None              # mês da visão do mês e dos lançamentos listados
    detail: MonthDetailOut | None
    year_in_groups: list[GroupRowOut]
    year_out_groups: list[GroupRowOut]
    month_options: list[str]
    movements: list[MovementOut]
    counterparts: list[CounterpartOut]
    saida_options: list[str]
    entrada_options: list[str]
    saida_groups: list[dict] = []     # [{group, categories}]: as mesmas opções, por grupo
    entrada_groups: list[dict] = []
    ignore_label: str
    problems: list[str]


class RuleIn(BaseModel):
    key: str
    direction: str
    category: str | None   # None/"" volta para a classificação automática


class SavedOut(BaseModel):
    message: str
