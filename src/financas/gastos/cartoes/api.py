"""Porta de entrada do módulo Cartões: o que os outros módulos podem usar (o resto é interno)."""

from __future__ import annotations

from financas.core.categorias import SAIDA
from financas.gastos.cartoes.analysis import (
    Spend,
    add_months,
    categorize,
    commitments,
    display_names,
    installments,
    subscriptions,
)
from financas.gastos.cartoes.categories import CategoryStore
from financas.gastos.cartoes.gestao import Budget, Management
from financas.gastos.cartoes.gestao import build as build_management
from financas.gastos.cartoes.models import Statement, Transaction
from financas.gastos.cartoes.ports import CardSource
from financas.gastos.cartoes.readers import READERS
from financas.gastos.cartoes.repository import Loaded
from financas.gastos.cartoes.sources import card_file, card_source, load_cards


def card_month(ctx, month: str | None) -> Management:
    """A gestão de um mês de fatura (todos os cartões, sem teto): pessoal, negócio, compromissos e cortes."""
    tax = ctx.taxonomy()
    loaded = load_cards(ctx)
    spends = categorize(loaded.statements, card_rules(ctx), tax)
    return build_management(loaded.statements, spends, Budget(), month, lambda c: tax.group(c, SAIDA))


def card_rules(ctx) -> dict:
    """Suas regras de categoria por estabelecimento."""
    return CategoryStore(card_file(ctx, "categorias")).load()


__all__ = [
    "READERS",
    "CardSource",
    "CategoryStore",
    "Loaded",
    "Management",
    "Spend",
    "Statement",
    "Transaction",
    "add_months",
    "card_file",
    "card_month",
    "card_rules",
    "card_source",
    "categorize",
    "commitments",
    "display_names",
    "installments",
    "load_cards",
    "subscriptions",
]
