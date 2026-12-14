"""Visão da conta: lançamentos classificados, meses cobertos e previsão das saídas recorrentes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from financas.core.categorias import Taxonomy
from financas.gastos.conta.classify import Bill, CardIssuer, Movement, Recurring, classify, recurring
from financas.gastos.conta.repository import Loaded

PROJECT_IF_WITHIN = 62  # dias: só prevê o resto do ano se o último extrato for recente


@dataclass
class Account:
    moves: list[Movement]
    months: list[str]  # meses inteiros cobertos por extratos, em ordem
    last_day: date | None  # último dia coberto
    recurring: list[Recurring]

    def future_months(self, year: int, today: date) -> list[str]:
        """Meses do ano depois do último extrato (onde entram as saídas recorrentes previstas)."""
        if not self.last_day or (today - self.last_day).days > PROJECT_IF_WITHIN:
            return []
        # o mês do último extrato já tem dados reais (mesmo que parcial): a previsão começa no seguinte
        first = (self.last_day.year + (self.last_day.month == 12), self.last_day.month % 12 + 1)
        return [f"{year}-{m:02d}" for m in range(1, 13) if (year, m) >= first]


def analyze(
    loaded: Loaded,
    rules: dict[str, dict[str, str]],
    cards: tuple[CardIssuer, ...] = (),
    bills: tuple[Bill, ...] = (),
    tax: Taxonomy | None = None,
) -> Account:
    """`cards`: cartões com aba própria em Cartões; `bills`: as faturas deles (o pagamento não conta aqui)."""
    moves = classify(loaded.entries, rules, loaded.holder, cards, bills, tax)
    months: list[str] = []
    for s in loaded.statements:
        if s.full_month and s.label not in months:
            months.append(s.label)
    months.sort()
    last_day = max((s.end for s in loaded.statements), default=None)
    return Account(moves, months, last_day, recurring(moves, months))
