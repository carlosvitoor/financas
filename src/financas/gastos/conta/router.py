from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.gastos.cartoes.api import CategoryStore
from financas.gastos.conta.classify import IGNORE
from financas.gastos.conta.repository import AccountRepository
from financas.gastos.conta.schemas import RuleIn, SavedOut, SummaryOut
from financas.gastos.conta.service import ContaService
from financas.gastos.conta.store import RuleStore

router = APIRouter(prefix="/api/conta", tags=["conta"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def get_service(ctx: AppContext = Depends(get_context)) -> ContaService:
    root = ctx.settings.sources.conta
    cache = ctx.file_cache("conta")  # cada PDF só é lido de novo se mudar
    return ContaService(
        AccountRepository(root, cache, ctx.settings.start),
        RuleStore(root / "regras.json"),
        CategoryStore(ctx.settings.sources.cartoes / "categorias.json"),
        date.today(),
        ctx.settings.sources.cartoes,
        ctx.file_cache("cartoes"),
        ctx.taxonomy(),
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ano: int | None = None, mes: str | None = None, service: ContaService = Depends(get_service)) -> SummaryOut:
    return service.summary(ano, mes)


@router.post("/categorias", response_model=SavedOut)
def set_rule(body: RuleIn, service: ContaService = Depends(get_service)) -> SavedOut:
    try:
        name = service.set_rule(body.key, body.direction, body.category)
    except ValueError as error:
        raise InvalidFileError(str(error)) from None
    if not name:
        return SavedOut(message="Voltou para a classificação automática.")
    return SavedOut(message="Não entra mais na conta." if name == IGNORE else f"Categoria salva: {name}.")


@router.post("/extrato", response_model=SavedOut)
async def upload_statement(request: Request, service: ContaService = Depends(get_service)) -> SavedOut:
    content = await request.body()
    if not content:
        raise InvalidFileError("Arquivo vazio.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise InvalidFileError("Arquivo grande demais (máximo 20 MB).")
    statement, replaced = await run_in_threadpool(service.add_statement, content)
    period = f"{statement.start:%d/%m/%Y} a {statement.end:%d/%m/%Y}"
    action = "substituiu o anterior" if replaced else "adicionado"
    return SavedOut(
        message=f"Extrato de {period} {action} ({statement.file_name}). Saldos conferidos: {'sim' if not statement.problems else 'não, veja os avisos'}."
    )
