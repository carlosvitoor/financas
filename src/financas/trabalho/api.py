"""Porta de entrada do assunto Trabalho: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from decimal import Decimal

from financas.trabalho.banco_horas import SPEC as BANCO_HORAS_SPEC
from financas.trabalho.banco_horas.api import bank_hours_service
from financas.trabalho.ferias import SPEC as FERIAS_SPEC
from financas.trabalho.ferias.api import ferias_service
from financas.trabalho.fgts import SPEC as FGTS_SPEC
from financas.trabalho.fgts.api import fgts_service
from financas.trabalho.holerites.api import Payslip, PayslipKind, payroll_profiles, payslip_repository
from financas.trabalho.rescisao import SPEC as RESCISAO_SPEC
from financas.trabalho.rescisao.api import rescisao_service
from financas.trabalho.salario import SPEC as SALARIO_SPEC
from financas.trabalho.salario.api import ADVANCE, PAYROLL, present_salary, salary_service, salary_service_with

SPECS = (SALARIO_SPEC, BANCO_HORAS_SPEC, FERIAS_SPEC, RESCISAO_SPEC, FGTS_SPEC)


def base_salary(ctx) -> Decimal | None:
    """Salário-base bruto do holerite de folha mais recente (o que o banco olha para aprovar financiamento)."""
    docs = [p for p in payslip_repository(ctx).documents() if p.kind is PayslipKind.FOLHA and p.base_salary]
    return max(docs, key=lambda p: p.competence).base_salary if docs else None


__all__ = [
    "ADVANCE",
    "BANCO_HORAS_SPEC",
    "FERIAS_SPEC",
    "FGTS_SPEC",
    "PAYROLL",
    "RESCISAO_SPEC",
    "SALARIO_SPEC",
    "SPECS",
    "Payslip",
    "bank_hours_service",
    "base_salary",
    "ferias_service",
    "fgts_service",
    "payroll_profiles",
    "payslip_repository",
    "present_salary",
    "rescisao_service",
    "salary_service",
    "salary_service_with",
]
