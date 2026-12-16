"""Apartamento (cálculo puro): quanto é preciso ter para comprar e em que mês do plano isso acontece.

Regras do financiamento (tabela Price, a de parcela fixa, que é a que cabe na renda mais cedo):
- a parcela mais os seguros não passa de `income_share` da renda bruta;
- financia no máximo `1 - down_min` do preço;
- o FGTS pode ir para a entrada; ITBI, cartório e registro (`costs`) saem só do cofrinho.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)
CENT = Decimal("0.01")


def _r(v: Decimal) -> Decimal:
    return v.quantize(CENT, ROUND_HALF_UP)


@dataclass(frozen=True)
class Terms:
    price: Decimal
    down_min: Decimal
    costs: Decimal  # fração do preço
    rate_year: Decimal
    months: int
    income_share: Decimal
    insurance: Decimal


@dataclass(frozen=True)
class Loan:
    amount: Decimal  # financiado
    payment: Decimal  # parcela (sem seguros)
    first_interest: Decimal  # juros dentro da primeira parcela
    first_principal: Decimal  # parte da primeira parcela que abate a dívida (vira seu)
    total_interest: Decimal  # juros no contrato inteiro, sem adiantar nada


@dataclass(frozen=True)
class Month:
    competence: str
    savings: Decimal  # cofrinho no fim do mês
    fgts: Decimal

    @property
    def total(self) -> Decimal:
        return self.savings + self.fgts


@dataclass(frozen=True)
class Target:
    terms: Terms
    gross: Decimal
    max_payment: Decimal  # parcela máxima que o banco aceita (sem seguros)
    loan: Loan  # o maior financiamento possível
    down: Decimal  # entrada necessária
    costs: Decimal  # taxas em dinheiro
    months: tuple[Month, ...]
    ready: str | None  # primeiro mês do plano em que dá para comprar

    @property
    def needed(self) -> Decimal:
        return self.down + self.costs


def monthly_rate(rate_year: Decimal) -> Decimal:
    return Decimal(str((1 + float(rate_year)) ** (1 / 12) - 1))


def _factor(i: Decimal, n: int) -> Decimal:
    """Parcela Price por real financiado."""
    return i / (1 - (1 + i) ** -n)


def loan_for(amount: Decimal, terms: Terms) -> Loan:
    i = monthly_rate(terms.rate_year)
    payment = amount * _factor(i, terms.months)
    first_interest = amount * i
    return Loan(
        _r(amount),
        _r(payment),
        _r(first_interest),
        _r(payment - first_interest),
        _r(payment * terms.months - amount),
    )


def build_target(terms: Terms, gross: Decimal, months: Sequence[Month]) -> Target:
    i = monthly_rate(terms.rate_year)
    max_payment = max(gross * terms.income_share - terms.insurance, ZERO)
    by_income = max_payment / _factor(i, terms.months)
    amount = min(by_income, terms.price * (1 - terms.down_min))
    down = terms.price - amount
    costs = terms.price * terms.costs
    ready = next((m.competence for m in months if m.savings >= costs and m.total >= down + costs), None)
    return Target(terms, gross, _r(max_payment), loan_for(amount, terms), _r(down), _r(costs), tuple(months), ready)


def months_from(competences: Sequence[str], savings: Mapping[str, Decimal], fgts: Mapping[str, Decimal]) -> list[Month]:
    return [Month(c, savings.get(c, ZERO), fgts.get(c, ZERO)) for c in competences]
