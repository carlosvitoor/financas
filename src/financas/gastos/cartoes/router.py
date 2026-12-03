from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.gastos.cartoes.categories import CategoryStore
from financas.gastos.cartoes.repository import StatementRepository
from financas.gastos.cartoes.schemas import CategoryIn, SavedOut, SummaryOut
from financas.gastos.cartoes.service import CartoesService

router = APIRouter(prefix="/api/cartoes", tags=["cartoes"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def get_service(ctx: AppContext = Depends(get_context)) -> CartoesService:
    root = ctx.settings.sources.cartoes
    # cache por processo: ler um PDF leva ~1s, então cada fatura só é lida de novo se mudar
    cache = ctx.file_cache("cartoes")
    return CartoesService(
        StatementRepository(root, cache, ctx.settings.start),
        CategoryStore(root / "categorias.json"),
        date.today(),
        ctx.taxonomy(),
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(cartao: str | None = None, service: CartoesService = Depends(get_service)) -> SummaryOut:
    return service.summary(cartao)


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
