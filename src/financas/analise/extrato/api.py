"""Porta de entrada do módulo Extrato explicado: o que os outros módulos podem usar (o resto é interno)."""

from financas.analise.extrato.salario import build as salary_statement

__all__ = ["salary_statement"]
