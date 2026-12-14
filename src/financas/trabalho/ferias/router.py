from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.trabalho.banco_horas.api import bank_hours_service as build_bank_service
from financas.trabalho.ferias.presenter import present_ferias
from financas.trabalho.ferias.schemas import FeriasOut
from financas.trabalho.ferias.service import FeriasService
from financas.trabalho.holerites.api import payslip_repository

router = APIRouter(prefix="/api/ferias", tags=["ferias"])


def get_service(ctx: AppContext = Depends(get_context)) -> FeriasService:
    def bank_payments() -> list[tuple[str, Decimal]]:
        # Sem projeção: só as horas que já estão no banco entram na média.
        return [(p.competence, p.gross) for p in build_bank_service(ctx, projection=False).report().payments]

    return FeriasService(
        payslips=payslip_repository(ctx),
        calendar=ctx.calendar,
        bank_payments=bank_payments,
        today=date.today(),
        hours_divisor=int(ctx.settings.payroll.hours_divisor or 200),
    )


@router.get("/resumo", response_model=FeriasOut)
def summary(inicio: date | None = None, service: FeriasService = Depends(get_service)) -> FeriasOut:
    """`inicio`: dia em que as férias começariam (o padrão é o primeiro dia possível)."""
    return present_ferias(service.plan(inicio))
