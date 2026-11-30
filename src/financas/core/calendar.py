"""Calendário de feriados do Brasil, calculado (sem listas fixas por ano)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from functools import lru_cache

_FIXED = (
    (1, 1),  # Confraternização Universal
    (4, 21),  # Tiradentes
    (5, 1),  # Dia do Trabalho
    (9, 7),  # Independência
    (10, 12),  # Nossa Senhora Aparecida
    (11, 2),  # Finados
    (11, 15),  # Proclamação da República
    (11, 20),  # Consciência Negra (nacional desde 2024)
    (12, 25),  # Natal
)


def easter_sunday(year: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741 - letras do algoritmo de Meeus/Jones/Butcher, como na fonte
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


class BrazilCalendar:
    """Feriados nacionais, terça de Carnaval e Sexta-feira Santa.

    Corpus Christi e feriados locais entram por configuração.
    """

    def __init__(self, extra_holidays: Iterable[date] = (), corpus_christi: bool = False) -> None:
        self._extra = frozenset(extra_holidays)
        self._corpus_christi = corpus_christi
        self._year_cache = lru_cache(maxsize=None)(self._build_year)

    def _build_year(self, year: int) -> frozenset[date]:
        easter = easter_sunday(year)
        days = {date(year, m, d) for m, d in _FIXED}
        days.add(easter - timedelta(days=47))  # terça de Carnaval
        days.add(easter - timedelta(days=2))  # Sexta-feira Santa
        if self._corpus_christi:
            days.add(easter + timedelta(days=60))
        days.update(d for d in self._extra if d.year == year)
        return frozenset(days)

    def is_holiday(self, day: date) -> bool:
        return day in self._year_cache(day.year)

    def is_business_day(self, day: date) -> bool:
        return day.weekday() < 5 and not self.is_holiday(day)
