"""Entrada líquida mês a mês: todas as fontes de entrada, pelo contrato de fluxo (core/flows.py).

A tela não conhece nenhum módulo: agrupa por categoria o que cada fonte de entrada declara.
Uma fonte nova de entrada aparece aqui sozinha.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.core.flows import FlowResult

D = Decimal
# Ordem preferida das categorias conhecidas; categorias novas vêm depois, pelo total.
PREFERRED = ("salario", "banco_horas", "13", "ferias", "plr", "mercado_livre")


@dataclass
class MonthIncome:
    month: str
    actual: dict[str, Decimal] = field(default_factory=dict)
    projected: dict[str, Decimal] = field(default_factory=dict)

    def add(self, category: str, value: Decimal, projected: bool) -> None:
        bucket = self.projected if projected else self.actual
        bucket[category] = bucket.get(category, D(0)) + value


@dataclass
class IncomeReport:
    year: int
    years: list[int]
    today: date
    months: list[MonthIncome]
    received_until_today: Decimal
    categories: list[tuple[str, str, str]]  # (id, rótulo, tela de detalhe), na ordem de exibição
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class EntradasService:
    def __init__(self, collect: Callable[[int], FlowResult], today: date) -> None:
        self._collect = collect  # fluxo só das fontes de entrada
        self._today = today

    def report(self, year: int | None = None) -> IncomeReport:
        year = year or self._today.year
        flow = self._collect(year)
        months = [MonthIncome(f"{year}-{m:02d}") for m in range(1, 13)]
        href = {s.id: s.href for s in flow.sources}
        labels: dict[str, tuple[str, str]] = {}
        totals: dict[str, Decimal] = {}
        received = D(0)
        for item in flow.items:
            # o salário/Mercado Livre do extrato só confere a fonte; aqui vale a própria fonte
            if not item.month.startswith(f"{year}-") or item.covers:
                continue
            months[int(item.month[5:]) - 1].add(item.category_id, item.amount, item.projected)
            labels.setdefault(item.category_id, (item.category, href.get(item.source, "#")))
            totals[item.category_id] = totals.get(item.category_id, D(0)) + item.amount
            if not item.projected:
                received += item.amount
        order = sorted(labels, key=lambda c: (PREFERRED.index(c) if c in PREFERRED else len(PREFERRED), -totals[c]))
        return IncomeReport(
            year=year,
            years=sorted(flow.years | {self._today.year}),
            today=self._today,
            months=months,
            received_until_today=received,
            categories=[(c, *labels[c]) for c in order],
            warnings=flow.warnings,
            notes=flow.notes,
        )
