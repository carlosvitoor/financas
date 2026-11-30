"""Formato da API do banco de horas (contrato com o front-end)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class BalanceOut(BaseModel):
    minutes: int
    gross: float
    net: float


class PeriodOut(BaseModel):
    start: date
    end: date
    status: str
    applied_minutes: int
    projected_minutes: int
    total_minutes: int
    into_bank_minutes: int
    excess_minutes: int
    missing_days: int
    absent_days: int


class PaymentOut(BaseModel):
    competence: str
    pay_date: date
    period_start: date
    period_end: date
    status: str
    excess_minutes: int
    bank_paid_minutes: int
    gross: float
    net: float


class ClosingOut(BalanceOut):
    date: date
    pay_date: date


class HourValueOut(BaseModel):
    label: str
    into_bank: float
    over_normal_pct: float
    gross: float
    gross_with_dsr: float
    net: float


class HistoryOut(BaseModel):
    competence: str
    paid_on: date | None
    minutes: int
    bank_gross: float
    dsr_gross: float
    total_gross: float
    net_estimate: float


class ProfileOut(BaseModel):
    salary: float
    hourly_rate: float
    dsr_pct: float
    ir_pct: float
    net_pct: float
    sources: dict[str, str]


class PaceOut(BaseModel):
    minutes_per_workday: int
    sample_days: int


class SummaryOut(BaseModel):
    generated_at: datetime
    as_of: date
    cycle_start: date
    cycle_end: date
    balance_now: BalanceOut
    next_payment: PaymentOut | None
    closing: ClosingOut
    remaining: BalanceOut
    periods: list[PeriodOut]
    payments: list[PaymentOut]
    hour_values: list[HourValueOut]
    history: list[HistoryOut]
    profile: ProfileOut
    pace: PaceOut
    projection: bool
    warnings: list[str]
    files: list[str]


class DayOut(BaseModel):
    day: date
    kind: str
    punches: list[str]
    worked_minutes: int
    credit_minutes: int


class UploadOut(BaseModel):
    original: str
    name: str
    first_day: date
    last_day: date
    days: int
    duplicate: bool


class IngestedFileOut(BaseModel):
    name: str
    modified: str
    days_read: int
    applied: int
    in_use: int
    ignored: int


class DayChangeOut(BaseModel):
    day: date
    old: list[str]
    new: list[str]
    source: str
    at: datetime


class CycleOut(BaseModel):
    start: date
    end: date
    status: str  # "closed" | "open"
    days: int
    punched_days: int
    updated_at: datetime | None


class IngestionOut(BaseModel):
    files: list[IngestedFileOut]
    cycles: list[CycleOut]
    changes: list[DayChangeOut]
    conflicts: list[DayChangeOut]
    warnings: list[str]
