from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from starlette.concurrency import run_in_threadpool

from financas.analise.conta.presenter import present
from financas.analise.conta.schemas import ContaOut, ResaleIn, RuleIn, SavedOut
from financas.analise.conta.service import build, mark_resale
from financas.api.deps import get_context
from financas.context import AppContext
from financas.gastos.api import add_account_statement, set_account_rule

router = APIRouter(prefix="/api/conta", tags=["conta"])


@router.get("/resumo", response_model=ContaOut)
def summary(
    ctx: AppContext = Depends(get_context),
    mes: str | None = Query(None, pattern=r"^\d{4}-\d{2}$", description="AAAA-MM; sem ele, o último mês"),
) -> ContaOut:
    return present(build(ctx, date.today(), mes))


@router.post("/revenda", response_model=SavedOut)
def resale(body: ResaleIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    mark_resale(ctx, body.id, body.revenda)
    return SavedOut(message="Marcado como Revenda: sai daqui." if body.revenda else "Voltou para a Conta corrente.")


@router.post("/categorias", response_model=SavedOut)
def set_rule(body: RuleIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    return SavedOut(message=set_account_rule(ctx, body.key, body.direction, body.category))


@router.post("/extrato", response_model=SavedOut)
async def upload_statement(request: Request, ctx: AppContext = Depends(get_context)) -> SavedOut:
    content = await request.body()
    return SavedOut(message=await run_in_threadpool(add_account_statement, ctx, content))
