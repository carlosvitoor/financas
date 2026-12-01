from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.analise.entradas.presenter import present_income
from financas.analise.entradas.schemas import IncomeOut
from financas.analise.entradas.service import EntradasService
from financas.analise.fluxo.api import collect
from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.flows import ENTRADA

router = APIRouter(prefix="/api/entradas", tags=["entradas"])


def get_service(ctx: AppContext = Depends(get_context)) -> EntradasService:
    today = date.today()
    return EntradasService(lambda year: collect(ctx, year, today, direction=ENTRADA), today)


@router.get("/resumo", response_model=IncomeOut)
def summary(ano: int | None = None, service: EntradasService = Depends(get_service)) -> IncomeOut:
    return present_income(service.report(ano))
