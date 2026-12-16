"""Ciclo do banco e seus meses de apuração."""

from __future__ import annotations

from datetime import date, timedelta

from financas.core.months import add as add_months
from financas.trabalho.banco_horas.domain.models import SubPeriod
from financas.trabalho.banco_horas.domain.rules import BankRules


def cycle_of(reference: date, rules: BankRules) -> list[SubPeriod]:
    """Meses de apuração do banco que contém `reference`."""
    starts = sorted(
        date(year, month, rules.cycle_start_day)
        for year in (reference.year - 1, reference.year, reference.year + 1)
        for month in rules.cycle_start_months
    )
    start = max(s for s in starts if s <= reference)
    following = min(s for s in starts if s > start)
    months = (following.year - start.year) * 12 + following.month - start.month
    return [SubPeriod(add_months(start, i), add_months(start, i + 1) - timedelta(days=1)) for i in range(months)]
