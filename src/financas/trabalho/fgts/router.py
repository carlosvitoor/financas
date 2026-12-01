from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.trabalho.banco_horas.api import bank_hours_service as build_bank_service
from financas.trabalho.fgts.presenter import present_fgts
from financas.trabalho.fgts.schemas import FgtsOut, InformIn
from financas.trabalho.fgts.service import FgtsService
from financas.trabalho.fgts.store import FgtsStore
from financas.trabalho.holerites.api import payslip_repository
from financas.trabalho.salario.api import BankPayment

router = APIRouter(prefix="/api/fgts", tags=["fgts"])


def get_service(ctx: AppContext = Depends(get_context)) -> FgtsService:
    def bank_payments() -> list[BankPayment]:
        report = build_bank_service(ctx, projection=True).report()
        return [BankPayment(p.pay_date, p.gross, f"banco {p.competence}") for p in report.payments]

    return FgtsService(
        payslips=payslip_repository(ctx),
        calendar=ctx.calendar,
        store=FgtsStore(ctx.settings.sources.processed / "fgts.json"),
        bank_payments=bank_payments,
        today=date.today(),
    )


@router.get("/resumo", response_model=FgtsOut)
def summary(service: FgtsService = Depends(get_service)) -> FgtsOut:
    return present_fgts(service.report())


@router.post("/saldo", response_model=FgtsOut)
def inform_balance(body: InformIn, service: FgtsService = Depends(get_service)) -> FgtsOut:
    return present_fgts(service.inform(body.balance, body.date))
