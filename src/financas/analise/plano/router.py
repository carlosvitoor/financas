from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.analise.plano.presenter import present_plano
from financas.analise.plano.schemas import PlanoOut
from financas.analise.plano.service import build
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/plano", tags=["plano"])


@router.get("/resumo", response_model=PlanoOut)
def summary(ctx: AppContext = Depends(get_context)) -> PlanoOut:
    return present_plano(build(ctx, date.today()))
