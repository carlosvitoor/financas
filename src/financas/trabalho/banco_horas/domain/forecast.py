from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal


def recent_pace(credits: Sequence[Decimal], window: int) -> Decimal:
    """Média de crédito por dia útil nos últimos `window` dias com ponto."""
    sample = credits[-window:]
    return sum(sample, Decimal(0)) / len(sample) if sample else Decimal(0)
