"""Porta de entrada do módulo Despesas fixas."""

from financas.core.snapshot import remembered
from financas.gastos.fixas.service import build, session_bills

fixed_expenses = remembered("fixas")(build)

__all__ = ["fixed_expenses", "session_bills"]
