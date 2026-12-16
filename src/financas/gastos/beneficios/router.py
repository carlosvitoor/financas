from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.gastos.beneficios.api import benefit_fixed
from financas.gastos.beneficios.domain import build_benefit, month_uses, next_credit
from financas.gastos.beneficios.presenter import present_beneficios
from financas.gastos.beneficios.schemas import BeneficiosOut

router = APIRouter(prefix="/api/beneficios", tags=["beneficios"])
MONTHS = 6  # meses mostrados, a partir do atual


@router.get("/resumo", response_model=BeneficiosOut)
def summary(ctx: AppContext = Depends(get_context)) -> BeneficiosOut:
    cfg = ctx.settings.beneficio
    today, fixed = date.today(), benefit_fixed(ctx)
    benefit = build_benefit(cfg.name, cfg.monthly)
    uses = month_uses(benefit, fixed, f"{today:%Y-%m}", MONTHS, ctx.calendar) if benefit else []
    return present_beneficios(benefit, cfg.name, next_credit(today, ctx.calendar), fixed, uses, today, ctx.calendar)
