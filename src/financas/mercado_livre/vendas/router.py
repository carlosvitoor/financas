from __future__ import annotations

from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.core.money import brl_number
from financas.mercado_livre.vendas.presenter import present_summary
from financas.mercado_livre.vendas.schemas import ImportIn, ReleaseIn, SaleIn, SavedOut, SummaryOut, TaxIn, UploadOut
from financas.mercado_livre.vendas.service import MercadoLivreService, spec_for
from financas.mercado_livre.vendas.sheet import build_template
from financas.mercado_livre.vendas.sources import sales_service

router = APIRouter(prefix="/api/mercado-livre", tags=["mercado-livre"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def get_service(ctx: AppContext = Depends(get_context)) -> MercadoLivreService:
    return sales_service(ctx)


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
    sale = service.add_sale(body.produto, body.quantidade, body.recebido, body.data, body.observacao, body.recebimento)
    release = f" O dinheiro libera em {sale.paid_on:%d/%m/%Y}." if sale.release else ""
    return SavedOut(
        message=f"Venda registrada: {sale.quantity}x {sale.product}, lucro de R$ {brl_number(sale.profit)}. "
        f"Saiu do estoque.{release}"
    )


@router.post("/recebimento", response_model=SavedOut)
def change_release(body: ReleaseIn, service: MercadoLivreService = Depends(get_service)) -> SavedOut:
    sale = service.change_release(body.linha, body.produto, body.recebimento)
    return SavedOut(
        message=f"Data atualizada: R$ {brl_number(sale.received)} de {sale.quantity}x {sale.product} "
        f"em {sale.paid_on:%d/%m/%Y}."
    )


@router.post("/estoque", response_model=SavedOut)
def add_import(body: ImportIn, service: MercadoLivreService = Depends(get_service)) -> SavedOut:
    items = [i.model_dump() for i in body.itens]
    lines = service.add_import(items, body.frete, body.imposto, body.data, body.observacao)
    units = sum(p.quantity for p in lines)
    total = sum(p.full_cost for p in lines)
    return SavedOut(
        message=f"Importação registrada: {len(lines)} produto(s), {units} unidade(s), custo total R$ {brl_number(total)} "
        "(com frete e imposto). Entrou no estoque."
    )


@router.post("/imposto", response_model=SavedOut)
def add_tax(body: TaxIn, service: MercadoLivreService = Depends(get_service)) -> SavedOut:
    items, amount = service.add_tax(body.importacao, body.valor)
    return SavedOut(
        message=f"Imposto de R$ {brl_number(amount)} lançado na importação #{body.importacao} "
        f"({len(items)} produto(s)). O custo desses produtos já inclui."
    )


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
