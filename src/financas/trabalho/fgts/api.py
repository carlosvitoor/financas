"""Porta de entrada do módulo FGTS."""

from financas.trabalho.fgts.router import get_service as fgts_service

__all__ = ["fgts_service"]
