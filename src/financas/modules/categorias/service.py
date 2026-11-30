"""Categorias: a lista única (grupo -> categoria) com o que caiu em cada uma, e o que falta classificar.

Junta compras dos cartões e lançamentos da conta do ano. Classificar aqui grava no mesmo lugar
que as telas Cartões e Conta corrente (vale para todos os lançamentos daquele nome).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from financas.core.categorias import SAIDA, UNCATEGORIZED, Taxonomy
from financas.modules.cartoes.api import CategoryStore, card_rules, categorize, display_names, load_cards
from financas.modules.conta.api import IGNORE, OTHER_CARD, PEOPLE, load_account

D = Decimal


@dataclass
class Usage:
    total: Decimal = D(0)
    count: int = 0
    names: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))


@dataclass(frozen=True)
class Pending:
    source: str  # "cartao" | "conta"
    key: str  # estabelecimento (cartão) ou contraparte (conta)
    direction: str
    name: str
    origin: str
    category: str  # Sem categoria | Pix para pessoas | Pix recebido...
    total: Decimal
    count: int


@dataclass
class Report:
    year: int
    tax: Taxonomy
    usage: dict[tuple[str, str], Usage]  # (direção, categoria) -> uso no ano
    pending: list[Pending]
    classified_share: Decimal | None  # parte das saídas (valor) com categoria de verdade
    problems: list[str]


AUTO_PENDING_OUT = {UNCATEGORIZED, PEOPLE}
AUTO_PENDING_IN = {"Pix recebido", "Outras entradas"}


def build(ctx, year: int) -> Report:
    tax = ctx.taxonomy()
    usage: dict[tuple[str, str], Usage] = defaultdict(Usage)
    pending: dict[tuple[str, str, str], list] = {}
    problems: list[str] = []

    cards = load_cards(ctx)
    problems += cards.problems
    spends = categorize(cards.statements, card_rules(ctx), tax)
    names = display_names(spends)
    bank = {s.card: s.bank for s in cards.statements}
    for sp in spends:
        t = sp.txn
        if t.kind == "pagamento" or t.day.year != year:
            continue
        name = names.get(t.merchant, t.description)
        u = usage[(SAIDA, sp.category)]
        u.total += t.amount
        u.count += 1
        u.names[name] += t.amount
        if sp.category == UNCATEGORIZED:
            row = pending.setdefault(
                ("cartao", t.merchant, SAIDA), [name, f"Cartão {bank[sp.card]}", sp.category, D(0), 0]
            )
            row[3] += t.amount
            row[4] += 1

    loaded, account = load_account(ctx)
    problems += loaded.problems
    if account is not None:
        for m in account.moves:
            if m.entry.day.year != year or m.category in (IGNORE, OTHER_CARD) or m.reason:
                continue
            u = usage[(m.direction, m.category)]
            u.total += m.value
            u.count += 1
            u.names[m.name] += m.value
            auto = m.source != "você" and m.category in (AUTO_PENDING_OUT if m.direction == SAIDA else AUTO_PENDING_IN)
            if auto:
                row = pending.setdefault(("conta", m.key, m.direction), [m.name, "Conta corrente", m.category, D(0), 0])
                row[3] += m.value
                row[4] += 1

    out = sum((u.total for (d, _), u in usage.items() if d == SAIDA), D(0))
    unknown = sum((u.total for (d, c), u in usage.items() if d == SAIDA and c in AUTO_PENDING_OUT), D(0))
    rows = [Pending(src, key, d, v[0], v[1], v[2], v[3], v[4]) for (src, key, d), v in pending.items() if v[3] > 0]
    rows.sort(key=lambda p: (p.direction != SAIDA, -p.total))
    return Report(year, tax, dict(usage), rows, (out - unknown) / out if out else None, problems)


def classify(ctx, source: str, key: str, direction: str, category: str | None) -> None:
    """Grava a categoria de um estabelecimento (cartão) ou de uma contraparte (conta)."""
    from financas.modules.conta.api import RuleStore

    if source == "cartao":
        CategoryStore(ctx.settings.sources.cartoes / "categorias.json").save(key, category)
    else:
        RuleStore(ctx.settings.sources.conta / "regras.json").save(direction, key, category)
