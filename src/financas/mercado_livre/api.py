"""Porta de entrada do assunto Mercado Livre: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from financas.mercado_livre.vendas import SPEC as MERCADO_LIVRE_SPEC
from financas.mercado_livre.vendas.router import get_service
from financas.mercado_livre.vendas.service import Release

SPECS = (MERCADO_LIVRE_SPEC,)


def sale_releases(ctx) -> list[Release]:
    """Dinheiro das vendas, no dia em que libera no Mercado Pago."""
    return get_service(ctx).releases()


__all__ = ["MERCADO_LIVRE_SPEC", "SPECS", "Release", "sale_releases"]
