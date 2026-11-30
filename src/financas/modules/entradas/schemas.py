"""Formato da API de entradas. Dinheiro líquido, em reais."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class SourceOut(BaseModel):
    id: str
    label: str
    href: str            # tela de detalhe da fonte
    actual: float
    projected: float


class MonthOut(BaseModel):
    month: str
    actual: float
    projected: float
    values: dict[str, float]            # real por fonte
    projected_values: dict[str, float]  # previsto por fonte


class BestMonthOut(BaseModel):
    month: str
    total: float


class KpisOut(BaseModel):
    total: float          # ano inteiro (real + previsto)
    received: float       # já entrou até hoje
    to_receive: float     # previsto/agendado até 31/12
    monthly_avg: float    # média dos meses com entrada
    best_month: BestMonthOut | None
    extra_share_pct: float | None  # parte que não é salário fixo


class IncomeOut(BaseModel):
    year: int
    years: list[int]
    today: date
    kpis: KpisOut
    sources: list[SourceOut]
    months: list[MonthOut]
    warnings: list[str]
    notes: list[str]     # como cada fonte é contada
