"""Fluxo do módulo Conta: o extrato é o que de fato entrou e saiu.

Nos meses com extrato, Entradas x Saídas usa a conta como base:
- salário, Pix seu (dinheiro do Mercado Livre) e fatura paga de cartão viram itens de caixa que
  correspondem às fontes Salário, Mercado Livre e Cartões (`covers`); essas fontes servem de conferência;
- Pix, boletos e débitos viram saídas da própria conta; Pix recebidos e afins, entradas;
- investimentos, crédito de consórcio/empréstimo e o que você marcou "Não contar" ficam "fora da conta"
  (mexem no saldo, mas não são entrada nem saída).
Assim: saldo inicial + entradas - saídas + fora da conta = saldo final do extrato.
Depois do último extrato, as saídas que se repetem todo mês entram como previsão.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from financas.core.flows import ENTRADA as FLOW_IN
from financas.core.flows import SAIDA as FLOW_OUT
from financas.core.flows import CashBalance, FlowItem, FlowResult, FlowSource, slug
from financas.modules.conta.analysis import load_account
from financas.modules.conta.classify import ENTRADA, Movement, Tag

OUT_ID, IN_ID = "conta-itau", "conta-itau-entradas"  # ids estáveis (usados nas preferências da tela)


def covered(m: Movement) -> FlowSource | None:
    """A fonte que este lançamento de caixa representa (salário, Mercado Livre, fatura de cartão)."""
    if m.tag is Tag.SALARY:
        return FlowSource("salario", "Salário", FLOW_IN, "#/salario")
    if m.tag is Tag.OWN_SALES:
        return FlowSource("mercado_livre", "Mercado Livre", FLOW_IN, "#/mercado-livre")
    if m.tag is Tag.CARD_BILL:
        return FlowSource(f"cartao-{m.card}", f"Cartão {m.card_name}", FLOW_OUT, "#/cartoes")
    return None


def account_flows(ctx, year: int, today: date) -> FlowResult:
    loaded, account = load_account(ctx)
    result = FlowResult(warnings=list(loaded.problems))
    if account is None:
        return result
    own = [
        FlowSource(OUT_ID, "Conta Itaú (Pix, boletos, débitos)", FLOW_OUT, "#/conta"),
        FlowSource(IN_ID, "Conta Itaú (Pix recebidos e outros)", FLOW_IN, "#/conta"),
    ]
    result.years = {m.entry.day.year for m in account.moves}
    result.notes.append(
        "Base: extrato da Conta Itaú (o que de fato entrou e saiu). O salário do extrato é conferido com os holerites, "
        "a fatura paga com as faturas dos cartões e o Pix seu com o Mercado Livre. Investimentos, crédito de consórcio/empréstimo "
        'e o que você marcou "Não contar" mexem no saldo mas não são entrada nem saída. Nos meses sem extrato, entram as previsões '
        "de cada fonte."
    )

    # meses do ano cobertos por extrato
    for s in loaded.statements:
        day = s.start
        while day <= s.end:
            if day.year == year:
                result.cash_months.add(f"{day:%Y-%m}")
            day = (day.replace(day=1) + timedelta(days=32)).replace(day=1)

    totals: dict[tuple[str, str, str, str, str | None, str], Decimal] = defaultdict(Decimal)
    sources: dict[str, FlowSource] = {}
    outside: dict[str, Decimal] = defaultdict(Decimal)
    reasons: dict[str, Decimal] = defaultdict(Decimal)
    for m in account.moves:
        if m.entry.day.year != year:
            continue
        cover = covered(m)
        if cover:
            sources.setdefault(cover.id, cover)
            label = cover.label if cover.direction == FLOW_IN else f"Fatura paga ({cover.label})"
            totals[
                (m.month, cover.id, slug(label), label, cover.id, "Cartões" if cover.direction == FLOW_OUT else label)
            ] += m.value
        elif m.counted:
            source = IN_ID if m.direction == ENTRADA else OUT_ID
            totals[(m.month, source, slug(m.category), m.category, None, m.group)] += m.value
        else:
            outside[m.month] += m.entry.amount
            reasons[m.reason or "Você marcou para não contar"] += m.entry.amount
    for (month, source, cat_id, category, cover, group), amount in sorted(
        totals.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])
    ):
        result.items.append(FlowItem(month, source, cat_id, category, amount, cash=True, covers=cover, group=group))
    # as fontes reais (Salário, Cartões...) vêm antes no registro e prevalecem; estas só cobrem a falta delas
    result.sources = own + list(sources.values())

    # saldo: o do fim do ano anterior (ou antes do primeiro extrato) e o do último dia lido no ano
    running = loaded.statements[0].opening
    if running is not None and loaded.statements[0].start.year <= year:
        opening, opening_day = running, loaded.statements[0].start - timedelta(days=1)
        for e in loaded.entries:
            if e.day.year < year:
                running += e.amount
                opening, opening_day = running, date(year - 1, 12, 31)
            elif e.day.year == year:
                running += e.amount
        last_day = min(max(s.end for s in loaded.statements), date(year, 12, 31))
        result.balance = CashBalance(opening, opening_day, running, last_day, dict(outside), dict(reasons))

    tax = ctx.taxonomy()
    for month in account.future_months(year, today):
        for r in account.recurring:
            result.items.append(
                FlowItem(
                    month, OUT_ID, slug(r.category), r.category, r.monthly, projected=True, group=tax.group(r.category)
                )
            )
    return result
