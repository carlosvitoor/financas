from __future__ import annotations

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.gastos.resumo.presenter import present_gastos
from financas.gastos.resumo.schemas import GastosOut
from financas.gastos.resumo.service import build

router = APIRouter(prefix="/api/gastos", tags=["gastos"])


@router.get("/resumo", response_model=GastosOut)
def summary(ctx: AppContext = Depends(get_context)) -> GastosOut:
    return present_gastos(build(ctx))
