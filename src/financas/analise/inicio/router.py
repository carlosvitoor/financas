from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.analise.inicio.presenter import present_inicio
from financas.analise.inicio.schemas import InicioOut
from financas.analise.inicio.service import build
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/inicio", tags=["inicio"])


@router.get("/resumo", response_model=InicioOut)
def summary(ctx: AppContext = Depends(get_context)) -> InicioOut:
    return present_inicio(build(ctx, date.today()))
