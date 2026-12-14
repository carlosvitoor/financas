from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends

from financas.analise.patrimonio.presenter import present
from financas.analise.patrimonio.schemas import (
    OpenBillIn,
    SavedOut,
    SavingsIn,
    SummaryOut,
)
from financas.analise.patrimonio.service import build, save_open_bill, save_savings
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/patrimonio", tags=["patrimonio"])
D = Decimal


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    return present(build(ctx, dt.date.today()))


@router.post("/cofrinho", response_model=SavedOut)
def savings(body: SavingsIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    save_savings(ctx, D(str(body.value)), body.day or dt.date.today())
    return SavedOut(message="Saldo do cofrinho salvo.")


@router.post("/fatura-aberta", response_model=SavedOut)
def open_bill(body: OpenBillIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    value = D(str(body.value)) if body.value is not None else None
    save_open_bill(ctx, body.card, value, dt.date.today())
    return SavedOut(message="Valor da fatura aberta salvo." if value is not None else "Valor da fatura aberta apagado.")
