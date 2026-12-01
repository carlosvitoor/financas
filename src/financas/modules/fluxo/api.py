"""Porta de entrada do módulo Entradas x Saídas."""

from financas.modules.fluxo.collect import collect
from financas.modules.fluxo.service import FluxoService

__all__ = ["FluxoService", "collect"]
