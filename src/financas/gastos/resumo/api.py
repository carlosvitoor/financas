"""Porta de entrada do módulo Gastos do mês (tela isolada: nada de fora usa)."""

from financas.gastos.resumo.domain import Out, build_months

__all__ = ["Out", "build_months"]
