"""Porta de entrada do módulo Salário: o que os outros módulos podem usar (o resto é interno)."""

from .domain import ADVANCE, BANK_PREFIXES, PAYROLL, BankPayment, Basis, build_basis, sum_lines, thirteenth_plan
from .extrato import build as salary_statement
from .presenter import present_salary
from .router import get_service as salary_service

__all__ = [
    "ADVANCE",
    "BANK_PREFIXES",
    "PAYROLL",
    "BankPayment",
    "Basis",
    "build_basis",
    "present_salary",
    "salary_service",
    "salary_statement",
    "sum_lines",
    "thirteenth_plan",
]
