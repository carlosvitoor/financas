"""Fluxo do módulo Cartões: cada cartão é uma fonte de saída.

O gasto de cada fatura sai no mês do vencimento, por categoria. Depois da última fatura, as
parcelas já contratadas e as assinaturas entram como previsão.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from financas.core.flows import SAIDA, FlowItem, FlowResult, FlowSource, slug
from financas.gastos.cartoes.analysis import categorize, commitments, display_names, installments, subscriptions
from financas.gastos.cartoes.categories import CategoryStore
from financas.gastos.cartoes.repository import StatementRepository

HISTORY_WINDOW = 7


def card_flows(ctx, year: int, today: date) -> FlowResult:
    root = ctx.settings.sources.cartoes
    cache = ctx.file_cache("cartoes")
    loaded = StatementRepository(root, cache, ctx.settings.start).load()
    rules = CategoryStore(root / "categorias.json").load()
    tax = ctx.taxonomy()
    result = FlowResult(
        warnings=list(loaded.problems),
        notes=[
            "Cartões: o gasto de cada fatura (soma das compras, por categoria) sai no mês do vencimento. "
            "Depois da última fatura, entram como previsão as parcelas já contratadas e as assinaturas."
        ],
    )
    by_card: dict[str, list] = defaultdict(list)
    for s in loaded.statements:
        by_card[s.card].append(s)

    for card, statements in sorted(by_card.items()):
        last = statements[-1]
        source_id = f"cartao-{card}"
        result.sources.append(
            FlowSource(
                source_id, f"Cartão {last.bank}{f' {last.card_last4}' if last.card_last4 else ''}", SAIDA, "#/cartoes"
            )
        )
        result.years |= {s.due.year for s in statements}
        spends = categorize(statements, rules, tax)
        totals: dict[tuple[str, str, str], Decimal] = defaultdict(Decimal)
        for sp in spends:
            totals[(sp.competence, sp.category, sp.group)] += sp.txn.amount
        for (month, category, group), amount in totals.items():
            if month.startswith(f"{year}-"):
                result.items.append(FlowItem(month, source_id, slug(category), category, amount, group=group))

        names = display_names(spends)
        window = [s.competence for s in statements][-HISTORY_WINDOW:]
        plan = commitments({card: last.competence}, installments(last, names), subscriptions(spends, window), months=12)
        for row in plan:
            if not row["competence"].startswith(f"{year}-"):
                continue
            if row["installments"]:
                result.items.append(
                    FlowItem(
                        row["competence"], source_id, "parcelas", "Parcelas já contratadas", row["installments"], True
                    )
                )
            if row["subscriptions"]:
                result.items.append(
                    FlowItem(row["competence"], source_id, "assinaturas", "Assinaturas", row["subscriptions"], True)
                )
    if not by_card:
        result.notes.append("Nenhuma fatura de cartão na pasta data/cartoes ainda.")
    return result
