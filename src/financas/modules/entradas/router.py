from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from ...api.deps import get_context
from ...context import AppContext
from ...core.flows import ENTRADA
from ..fluxo.api import collect
from .presenter import present_income
from .schemas import IncomeOut
from .service import EntradasService

router = APIRouter(prefix="/api/entradas", tags=["entradas"])


def get_service(ctx: AppContext = Depends(get_context)) -> EntradasService:
    today = date.today()
    return EntradasService(lambda year: collect(ctx, year, today, direction=ENTRADA), today)


@router.get("/resumo", response_model=IncomeOut)
def summary(ano: int | None = None, service: EntradasService = Depends(get_service)) -> IncomeOut:
    return present_income(service.report(ano))
