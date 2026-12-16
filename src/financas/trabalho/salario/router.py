from __future__ import annotations

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.trabalho.salario.presenter import present_salary
from financas.trabalho.salario.schemas import SalaryOut
from financas.trabalho.salario.service import SalarioService
from financas.trabalho.salario.sources import build_service

router = APIRouter(prefix="/api/salario", tags=["salario"])


def get_service(ctx: AppContext = Depends(get_context)) -> SalarioService:
    # O painel de salário é uma previsão: pede ao banco de horas a versão com projeção.
    return build_service(ctx, bank_projection=True)


@router.get("/resumo", response_model=SalaryOut)
def summary(
    ano: int | None = None, ctx: AppContext = Depends(get_context), service: SalarioService = Depends(get_service)
) -> SalaryOut:
    return present_salary(service.report(ano), service.years(), ctx.settings.payroll.hours_divisor)
