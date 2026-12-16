"""Plano de economia, mês a mês (cálculo puro).

Regra do plano:
- o salário do mês paga as despesas fixas, as parcelas que ainda correm e o dia a dia (um valor fixo por mês);
- o que sobra do salário vai para o cofrinho no dia do adiantamento: as contas grandes (aluguel, condomínio,
  terapia, luz) já saíram nos dias anteriores e o resto do mês fica coberto pelo que sobra na conta;
- toda entrada extra (13º, hora extra, férias, vendas) vai inteira para o cofrinho no dia em que cai;
- o cartão de benefícios não entra: não dá para tirar o dinheiro dele (é a comida e o transporte do mês).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class Income:
    day: date
    label: str
    amount: Decimal
    estimate: bool = False  # ainda não é certo (horas não batidas, 13º do ano que vem...)


@dataclass(frozen=True)
class Parcel:
    amount: Decimal
    ends: str  # competência da última parcela


@dataclass(frozen=True)
class Budget:
    """O que o salário paga todo mês antes de guardar."""

    fixed: Decimal
    parcels: tuple[Parcel, ...]
    daily: Decimal  # para gastar no dia a dia
    fixed_by: dict[str, Decimal] = field(default_factory=dict)  # fixas de um mês que muda (sessões do mês)


@dataclass(frozen=True)
class Savings:
    """O que foi para o cofrinho, pelo extrato: aplicações - resgates por mês, contados a partir de `since`."""

    by_month: dict[str, Decimal]
    read_until: date | None  # último dia lido do extrato
    since: date  # começo do plano: antes disso não conta


@dataclass(frozen=True)
class Transfer:
    """Uma ida para o cofrinho: o dia, de onde vem o dinheiro e quanto."""

    day: date
    label: str
    amount: Decimal
    estimate: bool


@dataclass(frozen=True)
class PlanMonth:
    competence: str
    salary: Decimal  # líquido do mês (adiantamento + folha)
    salary_day: date  # dia do adiantamento: quando mandar a sobra do salário
    fixed: Decimal
    parcels: Decimal
    daily: Decimal  # para gastar no dia a dia, do salário
    extras: tuple[Income, ...]
    saved: Decimal | None  # o que foi para o cofrinho no mês, pelo extrato (None: extrato ainda não chegou)
    read_until: date | None  # até que dia o extrato do mês foi lido
    cash: tuple[Transfer, ...] | None = None  # mês de hoje: as idas ao cofrinho da lista do Início (a mesma regra)

    @property
    def leftover(self) -> Decimal:
        """Sobra do salário depois de fixas, parcelas e dia a dia (negativa: não cabe)."""
        return self.salary - self.fixed - self.parcels - self.daily

    @property
    def transfers(self) -> tuple[Transfer, ...]:
        if self.cash is not None:
            return self.cash
        out = [Transfer(self.salary_day, "Sobra do salário", max(self.leftover, ZERO), estimate=False)]
        out += [Transfer(e.day, e.label, e.amount, e.estimate) for e in self.extras]
        return tuple(sorted((t for t in out if t.amount > 0), key=lambda t: t.day))

    @property
    def goal(self) -> Decimal:
        return sum((t.amount for t in self.transfers), ZERO)


@dataclass
class Plan:
    months: list[PlanMonth]
    daily: Decimal
    savings_start: Decimal | None = None  # cofrinho quando o plano começou
    known_until: date | None = None  # o cofrinho já inclui o que foi guardado até este dia (extrato)
    fgts: dict[str, Decimal] = field(default_factory=dict)  # FGTS previsto no fim de cada mês

    def savings_end(self, competence: str) -> Decimal | None:
        """Cofrinho previsto no fim do mês: o de hoje + tudo o que o plano manda depois do extrato lido."""
        if self.savings_start is None:
            return None
        known = self.known_until
        planned = sum(
            (
                t.amount
                for m in self.months
                if m.competence <= competence
                for t in m.transfers
                if not known or t.day > known
            ),
            ZERO,
        )
        return self.savings_start + planned

    @property
    def total(self) -> Decimal:
        return sum((m.goal for m in self.months), ZERO)


def fgts_by_month(
    competences: Sequence[str], balance: Decimal, rate: Decimal, deposit: Decimal, pending: dict[str, Decimal]
) -> dict[str, Decimal]:
    """FGTS no fim de cada mês: rende `rate` ao mês e recebe o depósito do mês anterior (8% do salário, `deposit`),
    ou o que já se sabe que cai naquele mês (`pending`: 13º, hora extra...)."""
    out = {}
    for c in competences:
        balance = balance * (1 + rate) + pending.get(c, deposit)
        out[c] = balance.quantize(Decimal("0.01"))
    return out


def parcels_in(parcels: Sequence[Parcel], competence: str) -> Decimal:
    return sum((p.amount for p in parcels if competence <= p.ends), ZERO)


def build_plan(
    competences: Sequence[str],
    salary: dict[str, tuple[date, Decimal]],
    budget: Budget,
    extras: Sequence[Income],
    savings: Savings,
) -> Plan:
    """`salary`: por competência, (dia do adiantamento, líquido do mês)."""
    months = []
    fixed, parcels, daily, saved = budget.fixed, budget.parcels, budget.daily, savings.by_month
    for c in competences:
        day, net = salary[c]
        first = max(date(int(c[:4]), int(c[5:]), 1), savings.since)
        read_until = savings.read_until
        read = read_until if read_until and read_until >= first else None
        months.append(
            PlanMonth(
                competence=c,
                salary=net,
                salary_day=day,
                fixed=budget.fixed_by.get(c, fixed),
                parcels=parcels_in(parcels, c),
                daily=daily,
                extras=tuple(sorted((e for e in extras if f"{e.day:%Y-%m}" == c), key=lambda e: e.day)),
                saved=saved.get(c, ZERO) if read else None,
                read_until=read,
            )
        )
    return Plan(months, daily)
