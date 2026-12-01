"""Valor do saldo do banco e da hora trabalhada a mais."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from financas.core.units import MINUTES_PER_HOUR
from financas.trabalho.banco_horas.domain.rules import BankRules, PayoutTier


def payout_gross(balance_minutes: Decimal, hourly_rate: Decimal, tiers: Sequence[PayoutTier]) -> Decimal:
    """Bruto do saldo (sem DSR), aplicando as faixas de pagamento por ordem."""
    remaining = max(Decimal(balance_minutes), Decimal(0))
    paid_floor = Decimal(0)
    total = Decimal(0)
    for tier in tiers:
        portion = remaining if tier.up_to_minutes is None else min(remaining, tier.up_to_minutes - paid_floor)
        total += portion / MINUTES_PER_HOUR * hourly_rate * tier.rate
        remaining -= portion
        paid_floor += portion
        if remaining <= 0:
            break
    return total


@dataclass(frozen=True)
class HourValue:
    label: str
    into_bank: Decimal  # horas que 1h trabalhada vira no banco
    over_normal_pct: Decimal  # acréscimo sobre a hora normal
    gross: Decimal
    gross_with_dsr: Decimal
    net: Decimal


def hour_values(rules: BankRules, hourly_rate: Decimal, dsr_ratio: Decimal, net_ratio: Decimal) -> list[HourValue]:
    """Quanto vale 1h trabalhada a mais, por tipo de dia e faixa de pagamento."""
    first, last = rules.payout_tiers[0], rules.payout_tiers[-1]
    limit_h = (first.up_to_minutes or 0) // MINUTES_PER_HOUR
    rows = []
    for tier, tag in ((first, f"até {limit_h}h"), (last, f"acima de {limit_h}h")):
        for off_day, multiplier in ((False, Decimal(1)), (True, rules.off_day_multiplier)):
            gross = hourly_rate * tier.rate * multiplier
            rows.append(
                HourValue(
                    label=("Domingo e feriado" if off_day else "Dia útil e sábado") + f", {tag}",
                    into_bank=multiplier,
                    over_normal_pct=(tier.rate * multiplier - 1) * 100,
                    gross=gross,
                    gross_with_dsr=gross * (1 + dsr_ratio),
                    net=gross * (1 + dsr_ratio) * net_ratio,
                )
            )
    return rows
