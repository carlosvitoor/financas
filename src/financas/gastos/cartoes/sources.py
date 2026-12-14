"""De onde vêm os dados de Cartões (o conector): o único lugar que sabe onde estão as faturas.

Trocar a origem das faturas = trocar a classe em `card_source`. O resto do sistema só chama `load_cards`.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from financas.core.jsonfile import JsonFile
from financas.gastos.cartoes.ports import CardSource
from financas.gastos.cartoes.repository import Loaded, StatementRepository


def card_source(ctx) -> CardSource:
    return StatementRepository(ctx.folder("cartoes"), ctx.file_cache("cartoes"), ctx.settings.start, paid_off(ctx))


def load_cards(ctx) -> Loaded:
    """Todas as faturas lidas (com os problemas de leitura): a mesma para todas as telas."""
    return ctx.memo("cartoes", lambda: card_source(ctx).load())


def card_file(ctx, name: str) -> Path:
    """O que você decide sobre os cartões (categorias.json, teto.json, quitacoes.json)."""
    return ctx.folder("cartoes") / f"{name}.json"


def paid_off(ctx) -> dict[str, date]:
    """Cartão -> dia em que você antecipou todas as parcelas (data/cartoes/quitacoes.json)."""
    raw = JsonFile(card_file(ctx, "quitacoes")).read(dict)
    return {card: date.fromisoformat(day) for card, day in raw.items()}
