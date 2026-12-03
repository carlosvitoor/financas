from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.revenda.registro.presenter import present
from financas.revenda.registro.schemas import (
    ResaleKeepIn,
    ResaleOrderIn,
    ResaleSaleIn,
    ResaleSavedOut,
    ResaleSummaryOut,
)
from financas.revenda.registro.service import ResaleService
from financas.revenda.registro.store import ResaleStore

router = APIRouter(prefix="/api/revenda", tags=["revenda"])


def get_service(ctx: AppContext = Depends(get_context)) -> ResaleService:
    return ResaleService(ResaleStore(ctx.settings.sources.revenda), date.today())


def _br(value) -> str:
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@router.get("/resumo", response_model=ResaleSummaryOut)
def summary(service: ResaleService = Depends(get_service)) -> ResaleSummaryOut:
    return present(service.report(), service.today)


@router.post("/pedidos", response_model=ResaleSavedOut)
def add_order(body: ResaleOrderIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    items = [(i.produto, i.quantidade, i.custo_unitario) for i in body.itens]
    o = service.add_order(body.fornecedor, items, body.frete, body.data, body.observacao)
    what = " + ".join(f"{i.quantity}x {i.product}" for i in o.items)
    return ResaleSavedOut(message=f"Pedido registrado: {what} de {o.supplier}, total R$ {_br(o.total)}.")


@router.post("/vendas", response_model=ResaleSavedOut)
def add_sale(body: ResaleSaleIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    s = service.add_sale(
        body.cliente, body.produto, body.quantidade, body.preco_unitario, body.frete, body.data, body.observacao
    )
    return ResaleSavedOut(
        message=f"Venda registrada: {s.quantity}x {s.product} para {s.customer}, recebido R$ {_br(s.received)}."
    )


@router.post("/pra-mim", response_model=ResaleSavedOut)
def add_keep(body: ResaleKeepIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    k = service.add_keep(body.produto, body.quantidade, body.data, body.observacao)
    return ResaleSavedOut(message=f"Registrado: {k.quantity}x {k.product} ficou para você. O custo sai do lucro.")


@router.delete("/pra-mim/{record_id}", response_model=ResaleSavedOut)
def remove_keep(record_id: int, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    service.remove("pra_mim", record_id)
    return ResaleSavedOut(message="Registro apagado.")


@router.delete("/pedidos/{record_id}", response_model=ResaleSavedOut)
def remove_order(record_id: int, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    service.remove("pedidos", record_id)
    return ResaleSavedOut(message="Pedido apagado.")


@router.delete("/vendas/{record_id}", response_model=ResaleSavedOut)
def remove_sale(record_id: int, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    service.remove("vendas", record_id)
    return ResaleSavedOut(message="Venda apagada.")
