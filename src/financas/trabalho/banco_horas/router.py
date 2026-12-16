from __future__ import annotations

from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.core.filecache import FileCache
from financas.trabalho.banco_horas.domain.rules import BankRules
from financas.trabalho.banco_horas.infra.timesheet_ingestor import TimesheetIngestor
from financas.trabalho.banco_horas.infra.timesheet_repository import TimesheetRepository
from financas.trabalho.banco_horas.infra.timesheet_store import TimesheetStore
from financas.trabalho.banco_horas.presenter import present_days, present_ingestion, present_summary
from financas.trabalho.banco_horas.schemas import DayOut, IngestionOut, SummaryOut, UploadOut
from financas.trabalho.banco_horas.service import BancoHorasService
from financas.trabalho.holerites.api import payroll_profiles, payslip_repository

router = APIRouter(prefix="/api/banco-horas", tags=["banco-horas"])
RULES = BankRules()
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def build_service(ctx: AppContext, projection: bool) -> BancoHorasService:
    """Monta o serviço com as peças compartilhadas do contexto (usado também pelo módulo Salário)."""
    timesheets = ctx.singleton("banco_horas.timesheets", lambda: _build_timesheets(ctx))
    return BancoHorasService(
        timesheets=timesheets,
        payslips=payslip_repository(ctx),
        profiles=payroll_profiles(ctx),
        calendar=ctx.calendar,
        rules=RULES,
        december_payday=ctx.settings.payroll.december_payday,
        projection=projection,
    )


def get_service(ctx: AppContext = Depends(get_context)) -> BancoHorasService:
    return build_service(ctx, ctx.settings.banco_horas.projection)


def _build_timesheets(ctx: AppContext) -> TimesheetRepository:
    store = TimesheetStore(ctx.settings.sources.processed / "ponto")
    return TimesheetRepository(
        TimesheetIngestor(ctx.sources["timesheets"], FileCache(), store, RULES), ctx.settings.start
    )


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
