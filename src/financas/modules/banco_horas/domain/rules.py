from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PayoutTier:
    """Faixa de pagamento do saldo: `up_to_minutes` None significa "sem limite"."""

    up_to_minutes: int | None
    rate: Decimal  # multiplicador da hora normal


@dataclass(frozen=True)
class BankRules:
    """Regras do banco quadrimestral. Troque aqui se o acordo mudar."""

    daily_minutes: int = 8 * 60
    tolerance_minutes: int = 10
    off_day_multiplier: Decimal = Decimal("1.4")        # domingo e feriado
    monthly_credit_cap: int = 50 * 60
    monthly_debit_cap: int = 40 * 60
    excess_rate: Decimal = Decimal("1.75")              # excedente mensal
    payout_tiers: tuple[PayoutTier, ...] = (
        PayoutTier(120 * 60, Decimal("1.75")),
        PayoutTier(None, Decimal("2.00")),
    )
    cycle_start_months: tuple[int, ...] = (2, 6, 10)
    cycle_start_day: int = 11
    pace_window_days: int = 15
