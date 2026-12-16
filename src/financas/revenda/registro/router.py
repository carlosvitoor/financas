from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.money import brl_number
from financas.revenda.registro.presenter import present
from financas.revenda.registro.schemas import (
    ResaleOrderIn,
    ResaleSaleIn,
    ResaleSavedOut,
    ResaleSummaryOut,
    ResaleSupplierIn,
)
from financas.revenda.registro.service import ResaleService
from financas.revenda.registro.sources import resale_store

router = APIRouter(prefix="/api/revenda", tags=["revenda"])


def get_service(ctx: AppContext = Depends(get_context)) -> ResaleService:
    return ResaleService(resale_store(ctx), date.today())


@router.get("/resumo", response_model=ResaleSummaryOut)
def summary(service: ResaleService = Depends(get_service)) -> ResaleSummaryOut:
    return present(service.report(), service.today, service.suppliers())


@router.post("/fornecedores", response_model=ResaleSavedOut)
def save_supplier(body: ResaleSupplierIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    s, renamed = service.save_supplier(
        body.nome, body.custos_unitarios, body.minimo, body.nomes_pix,
        body.observacao, body.id,
    )  # fmt: skip
    if renamed:
        return ResaleSavedOut(message=f"Fornecedor salvo: {renamed} agora é {s.name}, também nos pedidos.")
    return ResaleSavedOut(message=f"Fornecedor {s.name} {'salvo' if body.id else 'cadastrado'}.")


@router.delete("/fornecedores/{record_id}", response_model=ResaleSavedOut)
def remove_supplier(record_id: int, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    service.remove("fornecedores", record_id)
    return ResaleSavedOut(message="Fornecedor tirado do cadastro (os pedidos dele continuam).")


def _save_order(body: ResaleOrderIn, service: ResaleService, order_id: int = 0) -> ResaleSavedOut:
    items = [(i.produto, i.quantidade, i.custo_unitario) for i in body.itens]
    o = service.add_order(body.fornecedor, items, body.frete, body.data, body.observacao, order_id)
    what = " + ".join(f"{i.quantity}x {i.product} a R$ {brl_number(i.unit_cost)}" for i in o.items)
    verb = "alterado" if order_id else "registrado"
    return ResaleSavedOut(message=f"Pedido {verb}: {what} de {o.supplier}, total R$ {brl_number(o.total)}.")


def _save_sale(body: ResaleSaleIn, service: ResaleService, sale_id: int = 0) -> ResaleSavedOut:
    s = service.add_sale(
        body.cliente, body.produto, body.quantidade, body.preco_unitario, body.frete, body.data, body.observacao,
        sale_id, body.pedido,
    )  # fmt: skip
    if s.for_me:
        return ResaleSavedOut(message=f"Registrado: {s.quantity}x {s.product} ficou com você.")
    verb = "alterada" if sale_id else "registrada"
    if s.day > service.today:
        return ResaleSavedOut(
            message=f"Venda marcada para {s.day:%d/%m/%Y}: {s.quantity}x {s.product} para {s.customer}, "
            f"a receber R$ {brl_number(s.received)}."
        )
    return ResaleSavedOut(
        message=f"Venda {verb}: {s.quantity}x {s.product} para {s.customer}, recebido R$ {brl_number(s.received)}."
    )


@router.post("/pedidos", response_model=ResaleSavedOut)
def add_order(body: ResaleOrderIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    return _save_order(body, service)


@router.put("/pedidos/{record_id}", response_model=ResaleSavedOut)
def edit_order(record_id: int, body: ResaleOrderIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    return _save_order(body, service, record_id)


@router.post("/vendas", response_model=ResaleSavedOut)
def add_sale(body: ResaleSaleIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    return _save_sale(body, service)


@router.put("/vendas/{record_id}", response_model=ResaleSavedOut)
def edit_sale(record_id: int, body: ResaleSaleIn, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    return _save_sale(body, service, record_id)


@router.delete("/pedidos/{record_id}", response_model=ResaleSavedOut)
def remove_order(record_id: int, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    service.remove("pedidos", record_id)
    return ResaleSavedOut(message="Pedido apagado.")


@router.delete("/vendas/{record_id}", response_model=ResaleSavedOut)
def remove_sale(record_id: int, service: ResaleService = Depends(get_service)) -> ResaleSavedOut:
    service.remove("vendas", record_id)
    return ResaleSavedOut(message="Venda apagada.")
