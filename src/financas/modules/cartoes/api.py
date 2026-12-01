"""Porta de entrada do módulo Cartões: o que os outros módulos podem usar (o resto é interno)."""

from __future__ import annotations

from financas.modules.cartoes.analysis import (
    Spend,
    add_months,
    categorize,
    commitments,
    display_names,
    installments,
    subscriptions,
)
from financas.modules.cartoes.categories import CategoryStore
from financas.modules.cartoes.models import Statement, Transaction
from financas.modules.cartoes.readers import READERS
from financas.modules.cartoes.repository import Loaded, StatementRepository


def load_cards(ctx) -> Loaded:
    """Todas as faturas lidas (com os problemas de leitura)."""
    return StatementRepository(ctx.settings.sources.cartoes, ctx.file_cache("cartoes")).load()


def card_rules(ctx) -> dict:
    """Suas regras de categoria por estabelecimento."""
    return CategoryStore(ctx.settings.sources.cartoes / "categorias.json").load()


__all__ = [
    "READERS",
    "CategoryStore",
    "Loaded",
    "Spend",
    "Statement",
    "StatementRepository",
    "Transaction",
    "add_months",
    "card_rules",
    "categorize",
    "commitments",
    "display_names",
    "installments",
    "load_cards",
    "subscriptions",
]
