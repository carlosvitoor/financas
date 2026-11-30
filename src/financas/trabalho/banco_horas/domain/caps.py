from __future__ import annotations

from decimal import Decimal
from typing import NamedTuple

from financas.trabalho.banco_horas.domain.rules import BankRules


class CapResult(NamedTuple):
    into_bank: Decimal  # o que entra no banco no mês
    excess: Decimal  # o que passa do teto e é pago no mês


def apply_monthly_caps(net_minutes: Decimal, rules: BankRules) -> CapResult:
    """Limites mensais: no máximo 50h positivas (o resto é pago) e 40h negativas."""
    into_bank = max(-Decimal(rules.monthly_debit_cap), min(net_minutes, Decimal(rules.monthly_credit_cap)))
    excess = max(Decimal(0), net_minutes - rules.monthly_credit_cap)
    return CapResult(into_bank, excess)
