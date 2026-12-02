"""Resultado do cálculo do banco de horas (modelo de aplicação, sem formato de API)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.trabalho.banco_horas.domain.models import SubPeriod
from financas.trabalho.banco_horas.domain.payout import HourValue
from financas.trabalho.holerites.api import PayrollProfile


@dataclass(frozen=True)
class PeriodReport:
    period: SubPeriod
    status: str  # "closed" | "running" | "forecast"
    applied: Decimal  # minutos já apurados
    projected: Decimal  # minutos projetados no ritmo recente
    into_bank: Decimal
    excess: Decimal
    missing_days: int
    absent_days: int

    @property
    def total(self) -> Decimal:
        return self.applied + self.projected


@dataclass(frozen=True)
class PaymentReport:
    competence: str
    pay_date: date
    period: SubPeriod
    status: str
    excess_minutes: Decimal
    bank_paid_minutes: Decimal
    gross: Decimal  # com DSR


@dataclass(frozen=True)
class HistoryItem:
    competence: str
    paid_on: date | None
    minutes: Decimal
    bank_gross: Decimal
    dsr_gross: Decimal
    ir_rate: Decimal


@dataclass(frozen=True)
class DayReport:
    day: date
    kind: str  # "workday" | "saturday" | "sunday" | "holiday"
    punches: tuple[int, ...]
    worked_minutes: int
    credit: Decimal


@dataclass(frozen=True)
class BankReport:
    as_of: date
    cycle_start: date
    cycle_end: date
    periods: list[PeriodReport]
    payments: list[PaymentReport]
    balance_now_minutes: Decimal
    balance_now_gross: Decimal
    closing_minutes: Decimal
    closing_gross: Decimal
    pace_minutes: Decimal
    pace_sample_days: int
    hour_values: list[HourValue]
    history: list[HistoryItem]
    profile: PayrollProfile
    file_names: list[str] = field(default_factory=list)
    ingestion_warnings: list[str] = field(default_factory=list)
    open_days: list[date] = field(default_factory=list)  # dias do ciclo sem a batida de saída (fora do banco)
