"""Montagem do Salário (o conector): holerites, coparticipação e o banco de horas."""

from __future__ import annotations

from datetime import date

from financas.trabalho.banco_horas.api import bank_hours_service
from financas.trabalho.holerites.api import payslip_copays, payslip_repository
from financas.trabalho.salario.domain import BankPayment
from financas.trabalho.salario.service import SalarioService


def bank_payments(ctx, projection: bool) -> list[BankPayment]:
    """Quando e quanto o banco de horas paga (projection=False: só as horas já batidas)."""
    report = bank_hours_service(ctx, projection=projection).report()
    return [BankPayment(p.pay_date, p.gross, f"banco {p.competence}") for p in report.payments]


def build_service(ctx, bank_projection: bool) -> SalarioService:
    """bank_projection=False: o banco de horas só com as horas já batidas (o que está confirmado)."""
    return SalarioService(
        payslips=payslip_repository(ctx),
        calendar=ctx.calendar,
        bank_payments=lambda: bank_payments(ctx, bank_projection),
        today=date.today(),
        december_payday=ctx.settings.payroll.december_payday,
        since=ctx.settings.start,
        copays=lambda: payslip_copays(ctx),
    )
