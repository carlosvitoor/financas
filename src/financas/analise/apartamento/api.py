"""Porta de entrada do módulo Apartamento (a tela Financiamento usa a meta daqui)."""

from financas.analise.apartamento.domain import Loan, Month, Target, build_target, loan_for
from financas.analise.apartamento.service import build as build_apartment

__all__ = ["Loan", "Month", "Target", "build_apartment", "build_target", "loan_for"]
