"""Quanto um dia soma (ou subtrai) do banco."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Protocol

from financas.modules.banco_horas.domain.models import DayRecord
from financas.modules.banco_horas.domain.rules import BankRules

SATURDAY = 5


class HolidayCalendar(Protocol):
    def is_holiday(self, day: date) -> bool: ...


def is_off_day(record: DayRecord, calendar: HolidayCalendar) -> bool:
    """Domingo ou feriado (pelo calendário ou pelo rótulo da fonte)."""
    return record.day.weekday() == 6 or calendar.is_holiday(record.day) or "feriado" in record.day_type.lower()


def punched_minutes(punches: tuple[int, ...]) -> int:
    """Soma dos pares entrada/saída; saída menor que entrada atravessa a meia-noite."""
    total = 0
    for start, end in zip(punches[0::2], punches[1::2]):
        total += (end + 1440 if end < start else end) - start
    return total


def worked_minutes(record: DayRecord, calendar: HolidayCalendar, rules: BankRules) -> int:
    """Minutos do dia, com a tolerância de 10 min em relação à jornada em dia útil."""
    total = punched_minutes(record.punches)
    is_workday = record.day.weekday() < SATURDAY and not is_off_day(record, calendar)
    if is_workday and record.has_punches and abs(total - rules.daily_minutes) <= rules.tolerance_minutes:
        return rules.daily_minutes
    return total


def daily_credit(record: DayRecord, calendar: HolidayCalendar, rules: BankRules) -> Decimal:
    """Minutos creditados (ou debitados) no banco por este dia."""
    worked = worked_minutes(record, calendar, rules)
    if is_off_day(record, calendar):
        return Decimal(worked) * rules.off_day_multiplier
    if record.day.weekday() == SATURDAY:
        return Decimal(worked)
    if not record.has_punches:
        return Decimal(0)
    return Decimal(worked - rules.daily_minutes)
