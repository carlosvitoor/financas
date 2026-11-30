"""Regras de calendário de folha reaproveitáveis por qualquer módulo."""

from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
from typing import Protocol


class BusinessCalendar(Protocol):
    def is_business_day(self, day: date) -> bool: ...


def payday(year: int, month: int, calendar: BusinessCalendar, december_day: int = 30) -> date:
    """Último dia útil do mês (em dezembro, no máximo o dia `december_day`)."""
    last = monthrange(year, month)[1]
    day = date(year, month, min(last, december_day) if month == 12 else last)
    while not calendar.is_business_day(day):
        day -= timedelta(days=1)
    return day
