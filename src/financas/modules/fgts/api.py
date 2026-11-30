"""Porta de entrada do módulo FGTS."""

from .router import get_service as fgts_service

__all__ = ["fgts_service"]
