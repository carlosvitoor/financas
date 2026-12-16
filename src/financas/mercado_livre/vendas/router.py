from __future__ import annotations

from datetime import date
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.mercado_livre.vendas.presenter import present_summary
from financas.mercado_livre.vendas.schemas import PurchaseIn, SaleIn, SavedOut, SummaryOut, UploadOut
from financas.mercado_livre.vendas.service import MercadoLivreService, spec_for
from financas.mercado_livre.vendas.sheet import build_template

router = APIRouter(prefix="/api/mercado-livre", tags=["mercado-livre"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def get_service(ctx: AppContext = Depends(get_context)) -> MercadoLivreService:
    return MercadoLivreService(ctx.settings.sources.mercado_livre, date.today(), ctx.settings.start)


def _br(value) -> str:
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@router.get("/resumo", response_model=SummaryOut)
def summary(ano: str | None = None, service: MercadoLivreService = Depends(get_service)) -> SummaryOut:
    state = service.state()
    today = service.today
    if ano == "todos":
        year = None
    elif ano and ano.isdigit():
        year = int(ano)
    else:  # padrão: ano atual, ou o último ano com vendas
        years = {s.day.year for s in state.sales}
        year = today.year if today.year in years or not years else max(years)
    return present_summary(state, year, today)


@router.post("/vendas", response_model=SavedOut)
def add_sale(body: SaleIn, service: MercadoLivreService = Depends(get_service)) -> SavedOut:
    sale = service.add_sale(body.produto, body.quantidade, body.recebido, body.data, body.observacao)
    return SavedOut(
        message=f"Venda registrada: {sale.quantity}x {sale.product}, lucro de R$ {_br(sale.profit)}. Saiu do estoque."
    )


@router.post("/estoque", response_model=SavedOut)
def add_purchase(body: PurchaseIn, service: MercadoLivreService = Depends(get_service)) -> SavedOut:
    p = service.add_purchase(
        body.produto, body.quantidade, body.custo_unitario, body.recebido_unitario, body.data, body.observacao
    )
    return SavedOut(message=f"Entrada registrada: {p.quantity}x {p.product} (custo total R$ {_br(p.cost)}).")


@router.get("/planilha")
def download_sheet(tipo: str = "vendas", service: MercadoLivreService = Depends(get_service)) -> FileResponse:
    """A planilha atual (criada a partir do modelo se ainda não existir)."""
    spec = spec_for(tipo)
    return FileResponse(
        service.ensure_sheet(spec), media_type=XLSX, filename=spec.file_name, headers={"Cache-Control": "no-store"}
    )


@router.get("/modelo")
def download_template(tipo: str = "vendas") -> Response:
    spec = spec_for(tipo)
    return Response(
        build_template(spec),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="modelo-{spec.file_name}"'},
    )


@router.post("/planilha", response_model=UploadOut)
async def upload_sheet(
    request: Request, tipo: str | None = None, service: MercadoLivreService = Depends(get_service)
) -> UploadOut:
    content = await request.body()
    if not content:
        raise InvalidFileError("Arquivo vazio.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise InvalidFileError("Arquivo grande demais (máximo 20 MB).")
    name = unquote(request.headers.get("x-filename", ""))
    spec, data = await run_in_threadpool(service.replace, content, tipo, name)
    return UploadOut(kind=spec.kind, records=len(data.records), problems=data.problems)
