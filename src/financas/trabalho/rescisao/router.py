from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.trabalho.banco_horas.api import bank_hours_service as build_bank_service
from financas.trabalho.fgts.api import fgts_service
from financas.trabalho.holerites.api import payslip_repository
from financas.trabalho.rescisao.domain import Fgts
from financas.trabalho.rescisao.presenter import present_rescisao
from financas.trabalho.rescisao.schemas import RescisaoOut
from financas.trabalho.rescisao.service import RescisaoService

router = APIRouter(prefix="/api/rescisao", tags=["rescisao"])


def get_service(ctx: AppContext = Depends(get_context)) -> RescisaoService:
    today = date.today()

    def bank_unpaid() -> Decimal:
        # Só as horas já batidas: o que ainda não saiu em holerite é pago na rescisão.
        payments = build_bank_service(ctx, projection=False).report().payments
        return sum((p.gross for p in payments if p.pay_date > today and p.gross > 0), Decimal(0))

    def fgts() -> Fgts:
        report = fgts_service(ctx).report()
        pending = sum((d.amount for d in report.deposits if not d.projected and d.due > today), Decimal(0))
        return Fgts(report.estimate_today, pending)

    return RescisaoService(
        payslips=payslip_repository(ctx),
        calendar=ctx.calendar,
        bank_unpaid=bank_unpaid,
        fgts=fgts,
        today=today,
        hours_divisor=int(ctx.settings.payroll.hours_divisor or 200),
    )


@router.get("/resumo", response_model=RescisaoOut)
def summary(service: RescisaoService = Depends(get_service)) -> RescisaoOut:
    return present_rescisao(service.simulate())
