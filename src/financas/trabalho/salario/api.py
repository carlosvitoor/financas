"""Porta de entrada do módulo Salário: o que os outros módulos podem usar (o resto é interno)."""

from financas.trabalho.salario.domain import (
    ADVANCE,
    BANK_PREFIXES,
    PAYROLL,
    BankPayment,
    Basis,
    build_basis,
    sum_lines,
    thirteenth_plan,
)
from financas.trabalho.salario.presenter import present_salary
from financas.trabalho.salario.router import build_service as salary_service_with
from financas.trabalho.salario.router import get_service as salary_service

__all__ = [
    "ADVANCE",
    "BANK_PREFIXES",
    "PAYROLL",
    "BankPayment",
    "Basis",
    "build_basis",
    "present_salary",
    "salary_service",
    "salary_service_with",
    "sum_lines",
    "thirteenth_plan",
]
