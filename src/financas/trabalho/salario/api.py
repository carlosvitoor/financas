"""Porta de entrada do módulo Salário: o que os outros módulos podem usar (o resto é interno)."""

from financas.trabalho.salario.domain import (
    ADVANCE,
    BANK_PREFIXES,
    PAYROLL,
    BankPayment,
    Basis,
    build_basis,
    require_basis,
    sum_lines,
    thirteenth_plan,
)
from financas.trabalho.salario.irrf import irrf
from financas.trabalho.salario.presenter import present_salary
from financas.trabalho.salario.router import get_service as salary_service
from financas.trabalho.salario.sources import bank_payments
from financas.trabalho.salario.sources import build_service as salary_service_with

__all__ = [
    "ADVANCE",
    "BANK_PREFIXES",
    "PAYROLL",
    "BankPayment",
    "Basis",
    "bank_payments",
    "build_basis",
    "irrf",
    "present_salary",
    "require_basis",
    "salary_service",
    "salary_service_with",
    "sum_lines",
    "thirteenth_plan",
]
