"""Porta de entrada do módulo Entradas x Saídas."""

from financas.analise.fluxo.collect import collect
from financas.analise.fluxo.service import FluxoService

__all__ = ["FluxoService", "collect"]
