"""Porta de entrada das conferências: o que as telas da análise podem usar (o resto é interno)."""

from financas.analise.conferencia.salario import build as salary_statement
from financas.analise.conferencia.salario import normal_salary

__all__ = ["normal_salary", "salary_statement"]
