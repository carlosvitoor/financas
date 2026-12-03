"""Porta de entrada do assunto Gastos: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from dataclasses import replace

from financas.gastos.cartoes import SPEC as _CARTOES
from financas.gastos.cartoes.api import (
    card_rules,
    categorize,
    commitments,
    display_names,
    installments,
    load_cards,
)
from financas.gastos.cartoes.datasets import DATASETS as _CARTOES_DATA
from financas.gastos.cartoes.flows import card_flows
from financas.gastos.categorias import SPEC as CATEGORIAS_SPEC
from financas.gastos.conta import SPEC as _CONTA
from financas.gastos.conta.api import (
    CARDS,
    ENTRADA,
    IGNORE,
    OTHER_CARD,
    PEOPLE,
    RESCUED,
    SAIDA,
    SALARY,
    SALES,
    SAVED,
    UNCATEGORIZED,
    Movement,
    Tag,
    amount_key,
    group_of,
    load_account,
)
from financas.gastos.conta.datasets import DATASETS as _CONTA_DATA
from financas.gastos.conta.flows import account_flows
from financas.gastos.fixas import SPEC as FIXAS_SPEC
from financas.gastos.fixas.api import fixed_expenses

# Telas do assunto, já ligadas ao que publicam: fluxo de dinheiro (Entradas x Saídas) e
# fontes de dados (Monte sua visão).
CONTA_SPEC = replace(_CONTA, flows=account_flows, datasets=_CONTA_DATA)
CARTOES_SPEC = replace(_CARTOES, flows=card_flows, datasets=_CARTOES_DATA)
SPECS = (CATEGORIAS_SPEC, CARTOES_SPEC, CONTA_SPEC, FIXAS_SPEC)

__all__ = [
    "CARDS",
    "CARTOES_SPEC",
    "CATEGORIAS_SPEC",
    "CONTA_SPEC",
    "ENTRADA",
    "FIXAS_SPEC",
    "IGNORE",
    "OTHER_CARD",
    "PEOPLE",
    "RESCUED",
    "SAIDA",
    "SALARY",
    "SALES",
    "SAVED",
    "SPECS",
    "UNCATEGORIZED",
    "Movement",
    "Tag",
    "amount_key",
    "card_rules",
    "categorize",
    "commitments",
    "display_names",
    "fixed_expenses",
    "group_of",
    "installments",
    "load_account",
    "load_cards",
]
