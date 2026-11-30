from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from ...api.deps import get_context
from ...context import AppContext
from ..banco_horas.api import bank_hours_service as build_bank_service
from .domain import BankPayment
from .presenter import present_salary
from .schemas import SalaryOut
from .service import SalarioService

router = APIRouter(prefix="/api/salario", tags=["salario"])


def get_service(ctx: AppContext = Depends(get_context)) -> SalarioService:
    def bank_payments() -> list[BankPayment]:
        # O painel de salário é uma previsão: pede ao banco de horas a versão com projeção.
        report = build_bank_service(ctx, projection=True).report()
        return [BankPayment(p.pay_date, p.gross, f"banco {p.competence}") for p in report.payments]

    return SalarioService(
        payslips=ctx.payslips,
        calendar=ctx.calendar,
        bank_payments=bank_payments,
        today=date.today(),
        december_payday=ctx.settings.payroll.december_payday,
    )


@router.get("/resumo", response_model=SalaryOut)
def summary(
    ano: int | None = None, ctx: AppContext = Depends(get_context), service: SalarioService = Depends(get_service)
) -> SalaryOut:
    return present_salary(service.report(ano), service.years(), ctx.settings.payroll.hours_divisor)
