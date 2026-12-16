"""Conta de meses, num lugar só. Competência = "AAAA-MM" (mês da fatura, do holerite, do caixa)."""

from __future__ import annotations

from calendar import monthrange
from datetime import date

START = "2026-12"  # o sistema começou aqui: as telas mês a mês não mostram nada antes disso


def _index(competence: str) -> int:
    return int(competence[:4]) * 12 + int(competence[5:7]) - 1


def shift(competence: str, n: int) -> str:
    """ "2026-12" + 1 -> "2027-01"."""
    i = _index(competence) + n
    return f"{i // 12}-{i % 12 + 1:02d}"


def gap(a: str, b: str) -> int:
    """Quantos meses de `a` até `b` ("2026-11" -> "2027-01" = 2)."""
    return _index(b) - _index(a)


def span(first: str, last: str) -> list[str]:
    """Todas as competências de `first` a `last`, inclusive."""
    return [shift(first, i) for i in range(gap(first, last) + 1)]


def clamp(year: int, month: int, day: int) -> date:
    """O dia no mês, sem passar do último (31 em fevereiro -> 28/29)."""
    return date(year, month, min(day, monthrange(year, month)[1]))


def same_day_next_month(day: date) -> date:
    """O mesmo dia no mês seguinte (ou o último dia, se ele não existir)."""
    year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)  # noqa: PLR2004
    return clamp(year, month, day.day)


def month_start(day: date, n: int = 0) -> date:
    """Primeiro dia do mês de `day`, andando `n` meses."""
    i = day.year * 12 + day.month - 1 + n
    return date(i // 12, i % 12 + 1, 1)


def add(day: date, n: int) -> date:
    """O mesmo dia, `n` meses depois (ou o último dia do mês, se ele não existir)."""
    first = month_start(day, n)
    return clamp(first.year, first.month, day.day)
