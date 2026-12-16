"""Porta de entrada da área Holerites: o que as outras áreas de Trabalho usam (o resto é interno)."""

from financas.trabalho.holerites.copays import Copay
from financas.trabalho.holerites.models import Payslip, PayslipKind, PayslipLine, VacationInfo
from financas.trabalho.holerites.profile import BANK_PREFIX, DSR_PREFIX, PayrollProfile, PayrollProfileProvider
from financas.trabalho.holerites.repository import PayslipRepository
from financas.trabalho.holerites.sources import payroll_profiles, payslip_copays, payslip_repository

__all__ = [
    "BANK_PREFIX",
    "DSR_PREFIX",
    "Copay",
    "PayrollProfile",
    "PayrollProfileProvider",
    "Payslip",
    "PayslipKind",
    "PayslipLine",
    "PayslipRepository",
    "VacationInfo",
    "payroll_profiles",
    "payslip_copays",
    "payslip_repository",
]
