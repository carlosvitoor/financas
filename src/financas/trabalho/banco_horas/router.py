from __future__ import annotations

from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.trabalho.banco_horas.presenter import present_days, present_ingestion, present_summary
from financas.trabalho.banco_horas.schemas import DayOut, IngestionOut, SummaryOut, UploadOut
from financas.trabalho.banco_horas.service import BancoHorasService
from financas.trabalho.banco_horas.sources import build_service

router = APIRouter(prefix="/api/banco-horas", tags=["banco-horas"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def get_service(ctx: AppContext = Depends(get_context)) -> BancoHorasService:
    return build_service(ctx, ctx.settings.banco_horas.projection)


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context), service: BancoHorasService = Depends(get_service)) -> SummaryOut:
    return present_summary(service.report(), projection=ctx.settings.banco_horas.projection)


@router.get("/dias", response_model=list[DayOut])
def cycle_days(service: BancoHorasService = Depends(get_service)) -> list[DayOut]:
    return present_days(service.cycle_days())


@router.post("/ponto", response_model=UploadOut)
async def upload_timesheet(request: Request, service: BancoHorasService = Depends(get_service)) -> UploadOut:
    """Corpo da requisição = o .xlsx; cabeçalho X-Filename = nome original (só para exibir)."""
    original = unquote(request.headers.get("x-filename", ""))
    content = await request.body()
    if not content:
        raise InvalidFileError("Arquivo vazio.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise InvalidFileError("Arquivo grande demais (máximo 20 MB).")
    added = await run_in_threadpool(service.add_timesheet, content)
    return UploadOut(original=original, **vars(added))


@router.get("/ingestao", response_model=IngestionOut)
def ingestion(service: BancoHorasService = Depends(get_service)) -> IngestionOut:
    return present_ingestion(service.ingestion())
