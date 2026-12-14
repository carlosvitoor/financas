from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.trabalho.fgts.presenter import present_fgts
from financas.trabalho.fgts.schemas import FgtsOut, InformIn
from financas.trabalho.fgts.service import FgtsService
from financas.trabalho.fgts.store import FgtsStore
from financas.trabalho.holerites.api import payslip_repository
from financas.trabalho.salario.api import bank_payments

router = APIRouter(prefix="/api/fgts", tags=["fgts"])


def get_service(ctx: AppContext = Depends(get_context)) -> FgtsService:
    return FgtsService(
        payslips=payslip_repository(ctx),
        calendar=ctx.calendar,
        store=FgtsStore(ctx.data_file("fgts")),
        bank_payments=lambda: bank_payments(ctx, projection=True),
        today=date.today(),
    )


@router.get("/resumo", response_model=FgtsOut)
def summary(service: FgtsService = Depends(get_service)) -> FgtsOut:
    return present_fgts(service.report())


@router.post("/saldo", response_model=FgtsOut)
def inform_balance(body: InformIn, service: FgtsService = Depends(get_service)) -> FgtsOut:
    return present_fgts(service.inform(body.balance, body.date))
