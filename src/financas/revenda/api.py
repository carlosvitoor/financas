"""Porta de entrada do assunto Revenda: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from financas.revenda.registro import SPEC as REVENDA_SPEC

SPECS = (REVENDA_SPEC,)

__all__ = ["REVENDA_SPEC", "SPECS"]
