from __future__ import annotations

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.gastos.cartoes.api import card_rules, categorize, display_names, load_cards
from financas.gastos.conta.api import IGNORE, OTHER_CARD, SAIDA, load_account
from financas.gastos.economizar.domain import Source, Spend, build_report, build_watches
from financas.gastos.economizar.presenter import present_economizar
from financas.gastos.economizar.schemas import EconomizarOut

router = APIRouter(prefix="/api/economizar", tags=["economizar"])


def _sources(ctx: AppContext) -> list[Source]:
    """Cada cartão é uma fonte, até o fechamento da última fatura; a conta vai até o último lançamento."""
    statements = load_cards(ctx).statements
    spends = categorize(statements, card_rules(ctx), ctx.taxonomy())
    names = display_names(spends)
    out = []
    for card in {st.card for st in statements}:
        rows = tuple(
            Spend(
                s.txn.day,
                s.category,
                f"{s.txn.merchant} {s.txn.description} {names.get(s.txn.merchant, '')}",
                s.txn.amount,
            )
            for s in spends
            if s.card == card and s.txn.kind != "pagamento"
        )
        out.append(Source(rows, max(st.closing for st in statements if st.card == card)))
    _, account = load_account(ctx)
    moves = account.moves if account else []
    bank = tuple(
        Spend(m.entry.day, m.category, f"{m.key} {m.name}", m.value)
        for m in moves
        if m.direction == SAIDA and m.category not in (IGNORE, OTHER_CARD) and not m.reason
    )
    if moves:
        out.append(Source(bank, max(m.entry.day for m in moves)))
    return out


@router.get("/resumo", response_model=EconomizarOut)
def summary(ctx: AppContext = Depends(get_context)) -> EconomizarOut:
    watches = build_watches((w.name, w.words, w.categories) for w in ctx.settings.economizar)
    return present_economizar(build_report(watches, _sources(ctx), ctx.settings.start))
