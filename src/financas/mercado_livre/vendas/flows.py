"""Fluxo do módulo Mercado Livre: o lucro de cada venda entra no mês da venda (só o real)."""

from __future__ import annotations

from datetime import date

from financas.core.errors import AppError
from financas.core.flows import ENTRADA, FlowItem, FlowResult, FlowSource
from financas.mercado_livre.vendas.service import MercadoLivreService


def sales_flows(ctx, year: int, today: date) -> FlowResult:
    result = FlowResult(
        sources=[FlowSource("mercado_livre", "Mercado Livre", ENTRADA, "#/mercado-livre")],
        notes=[
            "Mercado Livre: o lucro de cada venda (recebido já sem tarifas menos o custo do produto), no mês da venda. Não é projetado."
        ],
    )
    try:
        sales = MercadoLivreService(ctx.settings.sources.mercado_livre, today, ctx.settings.start).state().sales
    except AppError as error:
        result.warnings.append(f"Mercado Livre fora da conta: {error.message}")
        return result
    result.years = {s.day.year for s in sales}
    result.items = [
        FlowItem(f"{s.day.year}-{s.day.month:02d}", "mercado_livre", "mercado_livre", "Mercado Livre (lucro)", s.profit)
        for s in sales
        if s.day.year == year
    ]
    return result
