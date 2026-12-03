"""Porta de entrada da área Holerites: o que as outras áreas de Trabalho usam (o resto é interno)."""

from financas.trabalho.holerites.access import payroll_profiles, payslip_repository
from financas.trabalho.holerites.copays import Copay, copays
from financas.trabalho.holerites.models import Payslip, PayslipKind, PayslipLine, VacationInfo
from financas.trabalho.holerites.profile import BANK_PREFIX, DSR_PREFIX, PayrollProfile, PayrollProfileProvider
from financas.trabalho.holerites.repository import PayslipRepository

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
    "copays",
    "payroll_profiles",
    "payslip_repository",
]
