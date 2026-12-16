"""Início (cálculo puro): o período do salário em que hoje cai e quanto do dia a dia ainda dá para gastar."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class Period:
    """Do dia do adiantamento até a véspera do próximo. `upcoming`: o plano ainda não começou (é o primeiro)."""

    start: date
    end: date
    upcoming: bool


def period_of(today: date, paydays: Sequence[date]) -> Period | None:
    """`paydays`: os dias de adiantamento do plano, em ordem. None se não houver período (plano acabou)."""
    days = sorted(paydays)
    past = [d for d in days if d <= today]
    ahead = [d for d in days if d > today]
    if not past:
        if len(ahead) < 2:  # noqa: PLR2004 (precisa do adiantamento e do seguinte para saber o fim)
            return None
        return Period(ahead[0], ahead[1] - timedelta(days=1), upcoming=True)
    if not ahead:
        return None
    return Period(past[-1], ahead[0] - timedelta(days=1), upcoming=False)


@dataclass(frozen=True)
class DailySpend:
    day: date
    amount: Decimal


def spent_in(period: Period, spends: Sequence[DailySpend], read_until: date | None) -> tuple[Decimal, date | None]:
    """Gasto do dia a dia no período, até o último dia lido em todas as fontes. (gasto, lido até)"""
    if period.upcoming or not read_until or read_until < period.start:
        return ZERO, None
    until = min(read_until, period.end)
    return sum((s.amount for s in spends if period.start <= s.day <= until), ZERO), until


@dataclass(frozen=True, order=True)
class Reading:
    """Quanto a fatura aberta mostrava no app do banco em um dia."""

    day: date
    value: Decimal


def live_spent(readings: Sequence[Reading], start: date, last_closing: date | None) -> tuple[Decimal, date] | None:
    """Gasto no período que a fatura aberta mostra e a fatura em PDF ainda não: a leitura mais recente menos a
    última de antes do período (o que já estava lá). Leituras de até o fechamento da última fatura lida não contam
    (o PDF já tem aquelas compras). None: nenhuma leitura que valha."""
    valid = [r for r in readings if last_closing is None or r.day > last_closing]
    if not valid or valid[-1].day < start:
        return None
    before = [r for r in valid if r.day < start]
    base = before[-1].value if before else ZERO
    return max(valid[-1].value - base, ZERO), valid[-1].day
