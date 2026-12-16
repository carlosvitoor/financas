from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends

from financas.analise.financiamento import service as svc
from financas.analise.financiamento.presenter import present_financiamento as out
from financas.analise.financiamento.schemas import ContractIn, FinanciamentoOut, PaidIn
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/financiamento", tags=["financiamento"])


@router.get("/resumo", response_model=FinanciamentoOut)
def summary(yearly: Decimal | None = None, ctx: AppContext = Depends(get_context)) -> FinanciamentoOut:
    return out(svc.build(ctx, date.today(), yearly))


@router.post("/contrato", response_model=FinanciamentoOut)
def contract(body: ContractIn, ctx: AppContext = Depends(get_context)) -> FinanciamentoOut:
    return out(svc.save_contract(ctx, body.date, body.amount, body.rate_year, body.months))


@router.post("/amortizacao", response_model=FinanciamentoOut)
def amortize(body: PaidIn, ctx: AppContext = Depends(get_context)) -> FinanciamentoOut:
    return out(svc.add_paid(ctx, body.date, body.amount))


@router.delete("/amortizacao/{index}", response_model=FinanciamentoOut)
def remove(index: int, ctx: AppContext = Depends(get_context)) -> FinanciamentoOut:
    return out(svc.remove_paid(ctx, index))
