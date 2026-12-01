"""IRRF mensal (tabela progressiva), usado para projetar folhas e 13º.

Tabela vigente desde maio/2025, com desconto simplificado mensal. A partir de 2026 vale o
redutor da Lei 15.270/2025 (isenção até R$ 5.000 e redução parcial até R$ 7.350).
Conferido contra os holerites reais (folhas de 2025/2026 e 13º de dez/2025).
"""

from __future__ import annotations

from decimal import ROUND_DOWN, Decimal

D = Decimal
_BRACKETS: tuple[tuple[Decimal | None, Decimal, Decimal], ...] = (
    # (limite superior da base, alíquota, parcela a deduzir)
    (D("2428.80"), D("0"), D("0")),
    (D("2826.65"), D("0.075"), D("182.16")),
    (D("3751.05"), D("0.15"), D("394.16")),
    (D("4664.68"), D("0.225"), D("675.49")),
    (None, D("0.275"), D("908.73")),
)
SIMPLIFIED_DISCOUNT = D("607.20")
DEPENDENT_DEDUCTION = D("189.59")


def _cents(value: Decimal) -> Decimal:
    # A folha trunca os centavos do IR (ex.: 2.394,556 sai 2.394,55 no holerite).
    return value.quantize(D("0.01"), rounding=ROUND_DOWN)


def bracket_rate(base: Decimal) -> Decimal:
    for limit, rate, _ in _BRACKETS:
        if limit is None or base <= limit:
            return rate
    raise AssertionError("tabela sem última faixa")


def irrf(gross: Decimal, inss: Decimal, year: int, dependents: int = 0) -> Decimal:
    """IR retido sobre um rendimento mensal (ou sobre o 13º, tributado à parte)."""
    legal = inss + dependents * DEPENDENT_DEDUCTION
    base = max(gross - max(legal, SIMPLIFIED_DISCOUNT), D(0))
    tax = D(0)
    for limit, rate, deduction in _BRACKETS:
        if limit is None or base <= limit:
            tax = base * rate - deduction
            break
    tax = max(tax, D(0))
    if year >= 2026:
        tax = max(tax - _reducer_2026(gross, tax), D(0))
    return _cents(tax)


def _reducer_2026(gross: Decimal, tax: Decimal) -> Decimal:
    if gross <= D("5000"):
        return min(tax, D("312.89"))
    if gross <= D("7350"):
        return max(D("978.62") - D("0.133145") * gross, D(0))
    return D(0)
