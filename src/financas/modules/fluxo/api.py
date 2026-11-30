"""Porta de entrada do módulo Entradas x Saídas."""

from .collect import collect
from .service import FluxoService

__all__ = ["FluxoService", "collect"]
