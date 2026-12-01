"""Entradas x Saídas mês a mês, a partir do fluxo de todas as fontes.

Quando há extrato da conta (itens `cash`), ele é a base dos meses que cobre: é o que de fato
entrou e saiu. Nesses meses, as fontes que o extrato representa (`covers`: salário, cartões,
Mercado Livre) não somam de novo: viram conferência (extrato x holerites/faturas/planilha).
Nos meses sem extrato, valem as fontes (e as previsões delas).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.core.flows import ENTRADA, SAIDA, FlowItem, FlowResult, FlowSource

D = Decimal
COUNT, REFERENCE, SKIP = "count", "reference", "skip"


def _role(item: FlowItem, cash_month: bool, covered: set[str]) -> str:
    """Como o item entra no mês: soma no total, serve só de conferência com o extrato, ou fica de fora."""
    if cash_month and not item.cash and not item.projected and item.source in covered:
        return REFERENCE  # o extrato já mostra este dinheiro
    if not cash_month and item.cash:
        return SKIP
    return COUNT


@dataclass
class Month:
    month: str
    actual: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))  # fonte -> valor
    projected: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    cash: bool = False  # mês com extrato

    def total(self, sources: set[str], projected: bool | None = None) -> Decimal:
        buckets = [self.actual, self.projected] if projected is None else [self.projected if projected else self.actual]
        return sum((b.get(s, D(0)) for b in buckets for s in sources), D(0))


@dataclass
class Check:
    """Uma fonte conferida com o extrato nos meses que ele cobre."""

    source: FlowSource
    by_statement: Decimal  # o que o extrato mostra
    by_source: Decimal  # o que a fonte (holerites, faturas, planilha) diz
    months: dict[str, tuple[Decimal, Decimal]]  # mês -> (extrato, fonte)


@dataclass
class FlowReport:
    year: int
    today: date
    flow: FlowResult
    months: list[Month]
    categories: dict[str, dict[str, Decimal]]  # direção -> categoria -> total do ano
    category_labels: dict[str, str]
    category_groups: dict[str, str] = field(default_factory=dict)  # categoria -> grupo
    checks: list[Check] = field(default_factory=list)

    def ids(self, direction: str) -> set[str]:
        return {s.id for s in self.flow.sources if s.direction == direction}


class FluxoService:
    def __init__(self, collect: Callable[[int], FlowResult], today: date) -> None:
        self._collect = collect
        self._today = today

    def counted(self, year: int) -> tuple[FlowResult, list[tuple[FlowItem, FlowSource]]]:
        """Os itens que entram nos totais do mês (sem as conferências), com a fonte de cada um."""
        flow = self._unique(self._collect(year))
        months = {f"{year}-{m:02d}": f"{year}-{m:02d}" in flow.cash_months for m in range(1, 13)}
        by_id = {s.id: s for s in flow.sources}
        covered = {i.covers for i in flow.items if i.covers}
        return flow, [
            (item, by_id[item.source])
            for item in flow.items
            if item.month in months and item.source in by_id and _role(item, months[item.month], covered) == COUNT
        ]

    @staticmethod
    def _unique(flow: FlowResult) -> FlowResult:
        # a mesma fonte pode ser declarada pelo módulo dela e pelo extrato: vale a primeira (a do módulo)
        unique: dict[str, FlowSource] = {}
        for s in flow.sources:
            unique.setdefault(s.id, s)
        flow.sources = list(unique.values())
        return flow

    def report(self, year: int | None = None) -> FlowReport:
        year = year or self._today.year
        flow = self._unique(self._collect(year))

        months = {
            f"{year}-{m:02d}": Month(f"{year}-{m:02d}", cash=f"{year}-{m:02d}" in flow.cash_months)
            for m in range(1, 13)
        }
        direction = {s.id: s.direction for s in flow.sources}
        covered = {i.covers for i in flow.items if i.covers}
        categories: dict[str, dict[str, Decimal]] = {ENTRADA: defaultdict(Decimal), SAIDA: defaultdict(Decimal)}
        labels: dict[str, str] = {}
        groups: dict[str, str] = {}
        statement: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))  # fonte -> mês -> extrato
        reference: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))  # fonte -> mês -> fonte
        for item in flow.items:
            month = months.get(item.month)
            if month is None or item.source not in direction:
                continue
            role = _role(item, month.cash, covered)
            if role == REFERENCE:
                reference[item.source][item.month] += item.amount  # o extrato já mostra este dinheiro
                if direction[item.source] == SAIDA:
                    # "para onde vai": as compras do cartão por categoria dizem mais que "fatura paga"
                    categories[SAIDA][item.category_id] += item.amount
                    labels[item.category_id] = item.category
                    groups[item.category_id] = item.group or item.category
                continue
            if role == SKIP:
                continue
            if item.covers:
                statement[item.covers][item.month] += item.amount
            (month.projected if item.projected else month.actual)[item.source] += item.amount
            if not (item.covers and direction[item.source] == SAIDA):
                categories[direction[item.source]][item.category_id] += item.amount
                labels[item.category_id] = item.category
                groups[item.category_id] = item.group or item.category

        checks = []
        for s in flow.sources:
            if s.id not in covered:
                continue
            keys = sorted(set(statement[s.id]) | set(reference[s.id]))
            checks.append(
                Check(
                    s,
                    sum(statement[s.id].values(), D(0)),
                    sum(reference[s.id].values(), D(0)),
                    {k: (statement[s.id].get(k, D(0)), reference[s.id].get(k, D(0))) for k in keys},
                )
            )
        return FlowReport(
            year, self._today, flow, list(months.values()), categories, labels, category_groups=groups, checks=checks
        )
