"""Porta de entrada do assunto Mercado Livre: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from dataclasses import replace

from financas.mercado_livre.vendas import SPEC as _VENDAS
from financas.mercado_livre.vendas.flows import sales_flows

# Tela do assunto, já ligada ao que publica: fluxo de dinheiro (Entradas x Saídas).
MERCADO_LIVRE_SPEC = replace(_VENDAS, flows=sales_flows)
SPECS = (MERCADO_LIVRE_SPEC,)

__all__ = ["MERCADO_LIVRE_SPEC", "SPECS"]
