"""Negócios: o que entra e o que sai de uma mesma atividade, a partir da conta corrente.

Um negócio liga uma categoria de entrada (quem compra de você) a uma de saída (de quem você
compra). As categorias são as da Conta corrente: marcar um comprador aqui é o mesmo que escolher
a categoria dele lá, e vale para todos os Pix dele, passados e futuros.
Configuração em data/conta/negocios.json.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.modules.conta.api import ENTRADA, PEOPLE, SAIDA, Movement, load_account

D = Decimal
DEFAULT: list[dict] = []  # nenhum negócio vem pronto: os seus ficam em data/conta/negocios.json


@dataclass(frozen=True)
class Business:
    name: str
    income_category: str
    cost_category: str


@dataclass
class Party:
    key: str
    name: str
    direction: str
    count: int
    total: Decimal
    last_day: date
    category: str


@dataclass
class BusinessReport:
    business: Business
    months: dict[str, tuple[Decimal, Decimal]] = field(default_factory=dict)  # mês -> (entrou, saiu)
    buyers: list[Party] = field(default_factory=list)
    suppliers: list[Party] = field(default_factory=list)
    buyer_candidates: list[Party] = field(default_factory=list)  # Pix recebidos ainda sem negócio
    supplier_candidates: list[Party] = field(default_factory=list)  # Pix para pessoas ainda sem negócio


def load_businesses(root: Path) -> list[Business]:
    path = root / "negocios.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else DEFAULT
    return [Business(b["nome"], b["entrada"], b["saida"]) for b in data]


def _parties(moves: list[Movement]) -> list[Party]:
    groups: dict[tuple[str, str], list[Movement]] = defaultdict(list)
    for m in moves:
        groups[(m.direction, m.key)].append(m)
    out = []
    for (direction, key), ms in groups.items():
        latest = max(ms, key=lambda m: m.entry.day)
        out.append(
            Party(
                key,
                latest.name,
                direction,
                len(ms),
                sum((m.value for m in ms), D(0)),
                latest.entry.day,
                latest.category,
            )
        )
    return sorted(out, key=lambda p: -p.total)


def build(ctx, year: int) -> tuple[list[BusinessReport], list[str]]:
    root = ctx.settings.sources.conta
    loaded, account = load_account(ctx)
    if account is None:
        return [], loaded.problems
    moves = [m for m in account.moves if m.entry.day.year == year]
    businesses = load_businesses(root)
    taken = {b.income_category for b in businesses} | {b.cost_category for b in businesses}
    reports = []
    for b in businesses:
        income = [m for m in moves if m.direction == ENTRADA and m.category == b.income_category]
        cost = [m for m in moves if m.direction == SAIDA and m.category == b.cost_category]
        months: dict[str, list[Decimal]] = defaultdict(lambda: [D(0), D(0)])
        for m in income:
            months[m.month][0] += m.value
        for m in cost:
            months[m.month][1] += m.value
        # só Pix de pessoas ainda sem classificação própria (não seguro, restituição, apostas...)
        candidates_in = [
            m
            for m in moves
            if m.direction == ENTRADA
            and m.entry.kind.startswith("PIX RECEBIDO")
            and m.category in ("Pix recebido", "Outras entradas")
            and m.category not in taken
        ]
        candidates_out = [m for m in moves if m.direction == SAIDA and m.category == PEOPLE]
        reports.append(
            BusinessReport(
                b,
                {k: (v[0], v[1]) for k, v in sorted(months.items())},
                _parties(income),
                _parties(cost),
                _parties(candidates_in),
                _parties(candidates_out),
            )
        )
    return reports, loaded.problems
