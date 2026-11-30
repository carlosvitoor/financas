"""Porta de entrada do módulo FGTS."""

from financas.modules.fgts.router import get_service as fgts_service

__all__ = ["fgts_service"]
