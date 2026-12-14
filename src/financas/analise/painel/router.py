from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query

from financas.analise.painel.presenter import present
from financas.analise.painel.schemas import GoalIn, PanelOut, SavedOut
from financas.analise.painel.service import build, set_goal
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/painel", tags=["painel"])


@router.get("/resumo", response_model=PanelOut)
def summary(
    ctx: AppContext = Depends(get_context),
    mes: str | None = Query(None, pattern=r"^\d{4}-\d{2}$", description="AAAA-MM; sem ele, o mês de hoje"),
) -> PanelOut:
    return present(*build(ctx, date.today(), mes))


@router.post("/metas", response_model=SavedOut)
def goal(body: GoalIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    value = Decimal(str(body.valor)) if body.valor is not None else None
    return SavedOut(message=set_goal(ctx, body.tipo, value))
