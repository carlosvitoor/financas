"""Formato da API de Entradas x Saídas. Dinheiro líquido, em reais."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class SourceOut(BaseModel):
    id: str
    label: str
    direction: str       # "entrada" | "saida"
    href: str
    actual: float
    projected: float


class MonthOut(BaseModel):
    month: str
    entradas: float              # real + previsto
    saidas: float
    entradas_projected: float    # parte prevista
    saidas_projected: float
    saldo: float
    acumulado: float
    by_source: dict[str, float]  # fonte -> real + previsto
    projected_by_source: dict[str, float]


class CategoryOut(BaseModel):
    id: str
    label: str
    value: float
    group: str = ""   # grupo da categoria (Moradia, Locomoção...)


class BestWorstOut(BaseModel):
    month: str
    saldo: float


class KpisOut(BaseModel):
    entradas: float
    saidas: float
    saldo: float
    savings_pct: float | None
    negative_months: int
    best: BestWorstOut | None
    worst: BestWorstOut | None


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class CheckMonthOut(BaseModel):
    month: str
    statement: float
    source: float


class CheckOut(BaseModel):
    id: str
    label: str
    direction: str
    compared_with: str            # "holerites", "faturas"...
    by_statement: float
    by_source: float
    difference: float
    ok: bool
    note: str
    months: list[CheckMonthOut]


class ReasonOut(BaseModel):
    reason: str
    value: float


class BalanceOut(BaseModel):
    opening: float
    opening_day: date
    entradas: float
    saidas: float
    outside: float
    expected: float                # inicial + entradas - saídas + fora
    closing: float                 # o saldo do extrato
    closing_day: date
    ok: bool
    reasons: list[ReasonOut]


class FluxoOut(BaseModel):
    year: int
    years: list[int]
    today: date
    kpis: KpisOut
    sources: list[SourceOut]
    months: list[MonthOut]
    entrada_categories: list[CategoryOut]
    saida_categories: list[CategoryOut]
    insights: list[InsightOut]
    cash_months: list[str]
    balance: BalanceOut | None
    checks: list[CheckOut]
    notes: list[str]
    warnings: list[str]
