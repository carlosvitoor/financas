from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.modules.fluxo.collect import collect
from financas.modules.fluxo.presenter import present_flow
from financas.modules.fluxo.schemas import FluxoOut
from financas.modules.fluxo.service import FluxoService

router = APIRouter(prefix="/api/fluxo", tags=["fluxo"])


def get_service(ctx: AppContext = Depends(get_context)) -> FluxoService:
    today = date.today()
    return FluxoService(lambda year: collect(ctx, year, today), today)


@router.get("/resumo", response_model=FluxoOut)
def summary(ano: int | None = None, service: FluxoService = Depends(get_service)) -> FluxoOut:
    return present_flow(service.report(ano))
