from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.flows import ENTRADA
from financas.modules.entradas.presenter import present_income
from financas.modules.entradas.schemas import IncomeOut
from financas.modules.entradas.service import EntradasService
from financas.modules.fluxo.api import collect

router = APIRouter(prefix="/api/entradas", tags=["entradas"])


def get_service(ctx: AppContext = Depends(get_context)) -> EntradasService:
    today = date.today()
    return EntradasService(lambda year: collect(ctx, year, today, direction=ENTRADA), today)


@router.get("/resumo", response_model=IncomeOut)
def summary(ano: int | None = None, service: EntradasService = Depends(get_service)) -> IncomeOut:
    return present_income(service.report(ano))
