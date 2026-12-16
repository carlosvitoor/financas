"""Financiamento (cálculo puro), tabela Price amortizando para reduzir o prazo ("abater as últimas parcelas").

A parcela fica igual; cada amortização extra abate a dívida e o contrato acaba antes. Os juros poupados são a
diferença entre os juros do contrato sem nada extra e os juros com as amortizações.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)
CENT = Decimal("0.01")


def _r(v: Decimal) -> Decimal:
    return v.quantize(CENT, ROUND_HALF_UP)


def monthly_rate(rate_year: Decimal) -> Decimal:
    return Decimal(str((1 + float(rate_year)) ** (1 / 12) - 1))


def payment_for(amount: Decimal, i: Decimal, n: int) -> Decimal:
    return amount * i / (1 - (1 + i) ** -n)


@dataclass(frozen=True)
class Run:
    payment: Decimal
    months: int  # parcelas até quitar
    interest: Decimal  # juros no contrato todo
    extra: Decimal  # total amortizado por fora
    balances: tuple[Decimal, ...]  # saldo devedor no fim de cada mês (índice 0 = fim do mês 1)


def run(amount: Decimal, rate_year: Decimal, n: int, extras: Mapping[int, Decimal] | None = None) -> Run:
    """`extras`: mês do contrato (1 = primeira parcela) -> valor amortizado logo depois da parcela desse mês."""
    extras = extras or {}
    i = monthly_rate(rate_year)
    pay = payment_for(amount, i, n)
    bal, interest, extra, k = amount, ZERO, ZERO, 0
    balances: list[Decimal] = []
    while bal > CENT and k < n:
        k += 1
        j = bal * i
        interest += j
        bal -= min(pay - j, bal)
        cut = min(extras.get(k, ZERO), bal)
        bal -= cut
        extra += cut
        balances.append(_r(bal))
    return Run(_r(pay), k, _r(interest), _r(extra), tuple(balances))


def plan_extras(n: int, yearly: Decimal, fgts_every: int, fgts_amount: Decimal) -> dict[int, Decimal]:
    """Estratégia: `yearly` todo mês 12 do contrato (13º) e o FGTS a cada `fgts_every` meses."""
    out: dict[int, Decimal] = {}
    for k in range(1, n + 1):
        add = (yearly if yearly and k % 12 == 0 else ZERO) + (
            fgts_amount if fgts_every and k % fgts_every == 0 else ZERO
        )
        if add:
            out[k] = add
    return out


@dataclass(frozen=True)
class Contract:
    day: date  # data da assinatura; 1ª parcela no mês seguinte
    amount: Decimal
    rate_year: Decimal
    months: int


@dataclass(frozen=True)
class Paid:
    day: date
    amount: Decimal


def month_of(contract: Contract, day: date) -> int:
    """Mês do contrato em que cai um dia (a 1ª parcela é no mês seguinte à assinatura)."""
    return max((day.year - contract.day.year) * 12 + day.month - contract.day.month, 1)


@dataclass(frozen=True)
class Tracking:
    base: Run  # sem amortizar nada
    now: Run  # com o que já foi amortizado
    elapsed: int  # parcelas já vencidas até hoje
    balance: Decimal  # saldo devedor hoje

    @property
    def saved(self) -> Decimal:
        return self.base.interest - self.now.interest

    @property
    def cut(self) -> int:
        return self.base.months - self.now.months


def track(contract: Contract, paid: Sequence[Paid], today: date) -> Tracking:
    extras: dict[int, Decimal] = {}
    for p in paid:
        k = month_of(contract, p.day)
        extras[k] = extras.get(k, ZERO) + p.amount
    base = run(contract.amount, contract.rate_year, contract.months)
    now = run(contract.amount, contract.rate_year, contract.months, extras)
    elapsed = min(max(month_of(contract, today) - (0 if today.day >= contract.day.day else 1), 0), now.months)
    balance = now.balances[elapsed - 1] if elapsed else contract.amount
    return Tracking(base, now, elapsed, balance)
