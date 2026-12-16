from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.gastos.beneficios.api import benefit_fixed
from financas.gastos.fixas.presenter import present
from financas.gastos.fixas.schemas import (
    GroupIn,
    HideIn,
    MonthlyIn,
    RenameIn,
    SavedOut,
    SummaryOut,
)
from financas.gastos.fixas.service import build
from financas.gastos.fixas.store import FixedStore

router = APIRouter(prefix="/api/fixas", tags=["fixas"])
D = Decimal


def _store(ctx: AppContext) -> FixedStore:
    return FixedStore(ctx.data_file("fixas"))


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    return present(build(ctx, dt.date.today()), benefit_fixed(ctx), ctx.calendar)


@router.post("/ocultar", response_model=SavedOut)
def hide(body: HideIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    _store(ctx).hide(body.id, body.hidden)
    return SavedOut(message="Não conta mais como fixa." if body.hidden else "Voltou para as despesas fixas.")


@router.post("/valor", response_model=SavedOut)
def monthly(body: MonthlyIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    if body.value is not None and body.value <= 0:
        raise InvalidFileError("O valor tem que ser maior que zero (deixe vazio para voltar à média do extrato).")
    value = D(str(body.value)).quantize(D("0.01")) if body.value is not None else None
    _store(ctx).set_monthly(body.name, value)
    return SavedOut(message="Valor mensal salvo." if value is not None else "Voltou para a média do extrato.")


@router.post("/grupo", response_model=SavedOut)
def group(body: GroupIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    name = " ".join((body.name or "").split())
    _store(ctx).group(body.payer_id, name or None)
    return SavedOut(message=f'Agora faz parte de "{name}".' if name else "Saiu da despesa.")


@router.post("/renomear", response_model=SavedOut)
def rename(body: RenameIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    new = " ".join(body.new.split())
    if not new:
        raise InvalidFileError("Dê um nome para a despesa.")
    report = build(ctx, dt.date.today())
    item = next((i for i in report.items if i.name == body.old), None)
    if item is None:
        raise InvalidFileError("Despesa não encontrada. Atualize a página.")
    _store(ctx).rename(body.old, new, [pid for pid, _, _ in item.payers])
    return SavedOut(message=f'Renomeada para "{new}".')
