"""Extrato explicado: todo o dinheiro que passou pela conta, dividido por assunto.

O extrato é a fonte principal. Cada lançamento vai para um assunto (Salário, Cartões, Negócios,
Moradia, Locomoção...) e cada assunto aponta para a tela que o detalha e diz se confere com a
própria fonte (holerites, faturas). O que não tem assunto fica em "Sem explicação", para você
classificar até chegar perto de zero.
Fecha com o saldo: saldo inicial + entrou - saiu = saldo final (o mesmo do banco).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from financas.gastos.api import (
    CARDS,
    ENTRADA,
    IGNORE,
    PEOPLE,
    RESCUED,
    SAIDA,
    SALARY,
    SALES,
    SAVED,
    UNCATEGORIZED,
    Movement,
    group_of,
    load_account,
)

D = Decimal
UNEXPLAINED = "Sem explicação"
AUTO_IN = {"Pix recebido", "Outras entradas"}

# assunto -> tela que detalha (os grupos de categoria vão para Categorias, exceto os que têm tela própria)
LINKS = {
    SALARY: "#/salario",
    SALES: "#/mercado-livre",
    CARDS: "#/cartoes",
    "Negócios": "#/pix",
    SAVED: "#/conta/historico",
    RESCUED: "#/conta/historico",
    "Moradia": "#/fixas",
    "Assinaturas": "#/fixas",
    UNEXPLAINED: "#/extrato",
    "Família": "#/conta/categorizar",
    **dict.fromkeys(
        (
            "Crédito do consórcio",
            "Empréstimo recebido",
            "Transferência entre contas suas",
            'Marcado como "não contar"',
            "Pix devolvido",
        ),
        "#/conta/categorizar",
    ),
}
# conferência que Entradas x Saídas já faz (fonte do fluxo -> assunto daqui)
CHECKED = {"salario": SALARY, "mercado_livre": SALES}


def unexplained(m: Movement) -> bool:
    """Lançamento que o sistema não sabe explicar: sem categoria, ou Pix de/para pessoa que você não classificou."""
    if m.source == "você" or m.reason:
        return False
    if m.direction == SAIDA:
        return m.category in (UNCATEGORIZED, PEOPLE)
    return m.category in AUTO_IN


def subject(m: Movement) -> str:
    return UNEXPLAINED if unexplained(m) else group_of(m)


@dataclass
class Row:
    label: str
    direction: str
    total: Decimal = D(0)
    count: int = 0
    categories: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))


@dataclass
class Report:
    year: int
    month: str | None
    months_available: list[str]
    opening: Decimal | None
    opening_day: date | None
    closing: Decimal | None
    closing_day: date | None
    rows: list[Row]
    months: list[tuple[str, Decimal, Decimal, Decimal]]  # (mês, entrou, saiu, sem explicação)
    pending: list[
        tuple[str, str, str, str, Decimal, int, date]
    ]  # (chave, direção, nome, categoria, total, vezes, último dia)
    problems: list[str]


def _balance_before(loaded, day: date) -> Decimal | None:
    """Saldo no fim do dia anterior a `day`, pelo saldo inicial do primeiro extrato + lançamentos."""
    first = loaded.statements[0]
    if first.opening is None:
        return None
    running = first.opening
    for e in loaded.entries:
        if e.day >= day:
            break
        running += e.amount
    return running


def build(ctx, year: int, month: str | None = None) -> Report:
    loaded, account = load_account(ctx)
    if account is None:
        return Report(year, month, [], None, None, None, None, [], [], [], loaded.problems)
    year_moves = [m for m in account.moves if m.entry.day.year == year]
    months_available = sorted({m.month for m in year_moves})
    month = month if month in months_available else None
    moves = [m for m in year_moves if month is None or m.month == month]

    rows: dict[tuple[str, str], Row] = {}
    pending: dict[tuple[str, str], list] = {}
    for m in moves:
        direction = ENTRADA if m.entry.amount > 0 else SAIDA
        label = subject(m)
        row = rows.setdefault((direction, label), Row(label, direction))
        row.total += abs(m.entry.amount)
        row.count += 1
        # detalhe: a categoria; quando não há (salário, fatura, cofrinho...), o nome de quem pagou/recebeu
        row.categories[m.name if label == UNEXPLAINED or m.category == IGNORE else m.category] += abs(m.entry.amount)
        if label == UNEXPLAINED:
            p = pending.setdefault((m.key, direction), [m.name, m.category, D(0), 0, m.entry.day])
            p[2] += abs(m.entry.amount)
            p[3] += 1
            p[4] = max(p[4], m.entry.day)

    by_month = []
    for mm in months_available:
        ins = sum((m.entry.amount for m in year_moves if m.month == mm and m.entry.amount > 0), D(0))
        outs = sum((-m.entry.amount for m in year_moves if m.month == mm and m.entry.amount < 0), D(0))
        unexp = sum((abs(m.entry.amount) for m in year_moves if m.month == mm and unexplained(m)), D(0))
        by_month.append((mm, ins, outs, unexp))

    # saldo do período
    if moves:
        start = date(year, int(month[5:]), 1) if month else date(year, 1, 1)
        start = max(start, loaded.statements[0].start)  # dados começam no primeiro extrato (ou no começo configurado)
        if month:
            nxt = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
            end = nxt - timedelta(days=1)
        else:
            end = date(year, 12, 31)
        last = max(s.end for s in loaded.statements)
        end = min(end, last)
        opening = _balance_before(loaded, start)
        closing = _balance_before(loaded, end + timedelta(days=1))
        opening_day, closing_day = start - timedelta(days=1), end
    else:
        opening = closing = opening_day = closing_day = None

    out = sorted(rows.values(), key=lambda r: (r.label == UNEXPLAINED, -r.total))
    pend = sorted(((k, d, v[0], v[1], v[2], v[3], v[4]) for (k, d), v in pending.items()), key=lambda x: -x[4])
    return Report(
        year, month, months_available, opening, opening_day, closing, closing_day, out, by_month, pend, loaded.problems
    )
