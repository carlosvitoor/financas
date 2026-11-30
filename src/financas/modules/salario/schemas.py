"""Formato da API do painel de salário (contrato com o front-end). Dinheiro em reais, líquido."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class CategoryOut(BaseModel):
    id: str
    label: str
    actual: float
    projected: float


class EntryOut(BaseModel):
    day: date
    category: str
    label: str
    net: float
    projected: bool
    detail: str


class MonthOut(BaseModel):
    month: str  # "AAAA-MM"
    actual: float
    projected: float
    by_category: dict[str, float]
    projected_by_category: dict[str, float]


class SalaryChangeOut(BaseModel):
    competence: str
    salary: float
    previous: float | None
    pct: float | None


class FixedMonthOut(BaseModel):
    advance: float
    folha: float
    total: float


class VacationOut(BaseModel):
    paid_on: date | None
    net: float
    leave_start: date | None
    leave_end: date | None
    next_right: date | None
    deadline: date | None


class KpisOut(BaseModel):
    received: float      # já caiu (holerites com data até hoje)
    to_receive: float    # de amanhã até 31/12 (holerites futuros + previsão)
    year_total: float
    salary: float | None
    hourly_rate: float | None
    fixed_month: FixedMonthOut | None


class SalaryOut(BaseModel):
    year: int
    today: date
    years: list[int]
    kpis: KpisOut
    categories: list[CategoryOut]
    months: list[MonthOut]
    entries: list[EntryOut]
    salary_changes: list[SalaryChangeOut]
    taxes: dict[str, float]
    vacation: VacationOut
    thirteenth_note: str
    assumptions: list[str]
    warnings: list[str]
