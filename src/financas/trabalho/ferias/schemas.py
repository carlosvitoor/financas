"""Formato da API de Férias."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class LineOut(BaseModel):
    label: str
    earning: float
    deduction: float


class ScenarioOut(BaseModel):
    id: str
    title: str
    days_off: int
    sold_days: int
    lines: list[LineOut]
    gross: float  # bruto do recibo de férias
    deductions: float  # INSS + IR
    net: float  # líquido: o que cai na conta
    leave_start: date
    leave_end: date
    return_day: date
    pay_day: date
    latest_start: date


class AverageItemOut(BaseModel):
    competence: str
    value: float
    projected: bool


class LastVacationOut(BaseModel):
    paid_on: date | None
    net: float
    leave_start: date | None
    leave_end: date | None
    days_off: int
    sold_days: int


class FeriasOut(BaseModel):
    today: date
    accrual_start: date
    accrual_end: date
    earliest: date
    deadline: date
    sell_request_until: date
    allowed_starts: list[date]
    start: date
    salary: float
    averages: float
    average_items: list[AverageItemOut]
    pay_advance_days: int
    scenarios: list[ScenarioOut]
    last: LastVacationOut | None
    warnings: list[str]
