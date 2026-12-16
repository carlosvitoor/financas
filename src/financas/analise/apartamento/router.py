from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.analise.apartamento.presenter import present_apartamento
from financas.analise.apartamento.schemas import ApartamentoOut
from financas.analise.apartamento.service import build
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/apartamento", tags=["apartamento"])


@router.get("/resumo", response_model=ApartamentoOut)
def summary(ctx: AppContext = Depends(get_context)) -> ApartamentoOut:
    return present_apartamento(build(ctx, date.today()))
