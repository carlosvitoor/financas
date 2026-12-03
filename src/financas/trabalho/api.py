"""Porta de entrada do assunto Trabalho: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from dataclasses import replace

from financas.trabalho.banco_horas import SPEC as _BANCO_HORAS
from financas.trabalho.banco_horas.api import bank_hours_service
from financas.trabalho.banco_horas.datasets import DATASETS as _PONTO_DATA
from financas.trabalho.fgts import SPEC as FGTS_SPEC
from financas.trabalho.fgts.api import fgts_service
from financas.trabalho.holerites.api import Payslip, payroll_profiles, payslip_repository
from financas.trabalho.salario import SPEC as _SALARIO
from financas.trabalho.salario.api import ADVANCE, PAYROLL, present_salary, salary_service, salary_service_with
from financas.trabalho.salario.datasets import DATASETS as _SALARIO_DATA
from financas.trabalho.salario.flows import salary_flows

# Telas do assunto, já ligadas ao que publicam: fluxo de dinheiro (Entradas x Saídas) e
# fontes de dados (Monte sua visão).
SALARIO_SPEC = replace(_SALARIO, flows=salary_flows, datasets=_SALARIO_DATA)
BANCO_HORAS_SPEC = replace(_BANCO_HORAS, datasets=_PONTO_DATA)
SPECS = (SALARIO_SPEC, BANCO_HORAS_SPEC, FGTS_SPEC)

__all__ = [
    "ADVANCE",
    "BANCO_HORAS_SPEC",
    "FGTS_SPEC",
    "PAYROLL",
    "SALARIO_SPEC",
    "SPECS",
    "Payslip",
    "bank_hours_service",
    "fgts_service",
    "payroll_profiles",
    "payslip_repository",
    "present_salary",
    "salary_service",
    "salary_service_with",
]
