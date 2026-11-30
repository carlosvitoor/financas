"""Conversões e arredondamentos usados em todo o sistema."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

MINUTES_PER_HOUR = 60
_CENT = Decimal("0.01")


def to_money(value: Decimal) -> Decimal:
    """Arredonda para centavos (meio para cima)."""
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def hours_to_minutes(hours: int | Decimal) -> int:
    return int(Decimal(hours) * MINUTES_PER_HOUR)


def round_minutes(minutes: Decimal | int) -> int:
    return int(Decimal(minutes).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
