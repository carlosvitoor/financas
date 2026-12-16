from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query

from financas.analise.mes.presenter import present
from financas.analise.mes.schemas import MonthOut
from financas.analise.mes.service import build, months
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/mes", tags=["mes"])


@router.get("/resumo", response_model=MonthOut)
def summary(
    ctx: AppContext = Depends(get_context),
    mes: str | None = Query(None, pattern=r"^\d{4}-\d{2}$", description="AAAA-MM; sem ele, o mês de hoje"),
) -> MonthOut:
    today = date.today()
    available = months(ctx, today)
    wanted = mes if mes in available else f"{today:%Y-%m}"
    v = build(ctx, today, date(int(wanted[:4]), int(wanted[5:]), 1))
    return present(v, wanted, available)
