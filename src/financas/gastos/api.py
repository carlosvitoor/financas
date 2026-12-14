"""Porta de entrada do assunto Gastos: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from financas.gastos.beneficios import SPEC as BENEFICIOS_SPEC
from financas.gastos.beneficios.api import benefit_months
from financas.gastos.cartoes import SPEC as CARTOES_SPEC
from financas.gastos.cartoes.api import (
    Management,
    card_month,
    card_rules,
    categorize,
    commitments,
    display_names,
    installments,
    load_cards,
)
from financas.gastos.categorias import SPEC as CATEGORIAS_SPEC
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
    add_account_statement,
    amount_key,
    group_of,
    load_account,
    set_account_rule,
)
from financas.gastos.economizar import SPEC as ECONOMIZAR_SPEC
from financas.gastos.fixas import SPEC as FIXAS_SPEC
from financas.gastos.fixas.api import fixed_expenses, session_bills
from financas.gastos.resumo import SPEC as GASTOS_SPEC

SPECS = (CATEGORIAS_SPEC, CARTOES_SPEC, FIXAS_SPEC, BENEFICIOS_SPEC, ECONOMIZAR_SPEC, GASTOS_SPEC)

__all__ = [
    "BENEFICIOS_SPEC",
    "CARDS",
    "CARTOES_SPEC",
    "CATEGORIAS_SPEC",
    "ECONOMIZAR_SPEC",
    "ENTRADA",
    "FIXAS_SPEC",
    "GASTOS_SPEC",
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
    "Management",
    "Movement",
    "Tag",
    "add_account_statement",
    "amount_key",
    "benefit_months",
    "card_month",
    "card_rules",
    "categorize",
    "commitments",
    "display_names",
    "fixed_expenses",
    "group_of",
    "installments",
    "load_account",
    "load_cards",
    "session_bills",
    "set_account_rule",
]
