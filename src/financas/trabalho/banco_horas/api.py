"""Porta de entrada do módulo Banco de horas."""

from financas.trabalho.banco_horas.router import build_service as bank_hours_service

__all__ = ["bank_hours_service"]
