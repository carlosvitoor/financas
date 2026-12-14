"""Lê cartões e conta e entrega as saídas de consumo, com o último dia que todas as fontes cobrem."""

from __future__ import annotations

from datetime import date

from financas.gastos.cartoes.api import card_rules, categorize, load_cards
from financas.gastos.conta.api import IGNORE, OTHER_CARD, SAIDA, Tag, load_account
from financas.gastos.resumo.domain import Month, Out, build_months

BUSINESS = "Negócios"


def build(ctx) -> list[Month]:
    tax = ctx.taxonomy()
    statements = load_cards(ctx).statements
    outs = [
        Out(s.txn.day, tax.group(s.category, SAIDA), s.category, s.txn.amount)
        for s in categorize(statements, card_rules(ctx), tax)
        if s.txn.kind != "pagamento" and not s.txn.installment
    ]
    ends = [
        max(st.closing or st.due for st in statements if st.card == card) for card in {st.card for st in statements}
    ]
    loaded, account = load_account(ctx)
    outs.extend(
        Out(m.entry.day, tax.group(m.category, SAIDA), m.category, m.value)
        for m in (account.moves if account else [])
        if m.direction == SAIDA
        and m.category not in (IGNORE, OTHER_CARD)
        and not m.reason
        and m.tag is not Tag.INVESTMENT
    )
    if loaded.statements:
        ends.append(max(s.end for s in loaded.statements))
    outs = [o for o in outs if o.group != BUSINESS]
    if not ends:
        return []
    return build_months(outs, ctx.settings.start or date.min, min(ends))
