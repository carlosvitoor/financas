from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from starlette.concurrency import run_in_threadpool

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.core.money import brl_number
from financas.gastos.cartoes.categories import CategoryStore
from financas.gastos.cartoes.gestao import BudgetStore
from financas.gastos.cartoes.schemas import BudgetIn, CategoryIn, SavedOut, SummaryOut
from financas.gastos.cartoes.service import CartoesService
from financas.gastos.cartoes.sources import card_file, card_source

router = APIRouter(prefix="/api/cartoes", tags=["cartoes"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def get_service(ctx: AppContext = Depends(get_context)) -> CartoesService:
    return CartoesService(
        card_source(ctx),
        CategoryStore(card_file(ctx, "categorias")),
        date.today(),
        ctx.taxonomy(),
        BudgetStore(card_file(ctx, "teto")),
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(
    cartao: str | None = None,
    mes: str | None = Query(
        None, pattern=r"^\d{4}-\d{2}$", description="AAAA-MM (mês da fatura); sem ele, o mais recente"
    ),
    service: CartoesService = Depends(get_service),
) -> SummaryOut:
    return service.summary(cartao, mes)


@router.post("/teto", response_model=SavedOut)
def set_budget(body: BudgetIn, service: CartoesService = Depends(get_service)) -> SavedOut:
    category, amount = service.set_budget(body.categoria, body.valor)
    where = f"de {category}" if category else "do mês (pessoal)"
    if amount is None:
        return SavedOut(message=f"Teto {where} retirado.")
    value = brl_number(amount)
    return SavedOut(message=f"Teto {where}: R$ {value}.")


@router.post("/categorias", response_model=SavedOut)
def set_category(body: CategoryIn, service: CartoesService = Depends(get_service)) -> SavedOut:
    name = service.set_category(body.merchant, body.category)
    return SavedOut(message=f"Categoria salva: {name}." if name else "Voltou para a categoria do banco.")


@router.post("/fatura", response_model=SavedOut)
async def upload_statement(request: Request, service: CartoesService = Depends(get_service)) -> SavedOut:
    content = await request.body()
    if not content:
        raise InvalidFileError("Arquivo vazio.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise InvalidFileError("Arquivo grande demais (máximo 20 MB).")
    statement, replaced = await run_in_threadpool(service.add_statement, content)
    due = statement.due.strftime("%d/%m/%Y")
    action = "substituiu a anterior" if replaced else "adicionada"
    return SavedOut(message=f"Fatura {statement.bank} com vencimento em {due} {action} ({statement.file_name}).")
