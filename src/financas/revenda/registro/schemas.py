"""Formato da API da Revenda. Dinheiro em reais."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel


class ResaleTotalsOut(BaseModel):
    profit: float  # lucro das vendas
    received: float  # tudo que os clientes pagaram (produto + frete)
    freight_charged: float  # frete cobrado dos clientes
    sold_cost: float  # custo das unidades vendidas
    sales: int
    units_sold: int
    orders: int
    units_ordered: int
    spent: float  # tudo que foi pago nos pedidos (itens + frete)
    freight_paid: float  # frete pago aos fornecedores
    on_hand: int  # unidades que ainda estão com você
    stock_value: float  # em mãos x custo por unidade
    cash: float  # recebido - gasto nos pedidos (o dinheiro que já voltou)
    margin_pct: float | None  # lucro / recebido


class ResaleProductOut(BaseModel):
    name: str
    ordered: int
    sold: int
    on_hand: int
    unit_cost: float | None  # itens + frete dos pedidos / unidades pedidas
    avg_price: float | None  # preço médio por unidade nas vendas (sem frete)
    stock_value: float


class ResaleSupplierOut(BaseModel):
    name: str
    orders: int
    units: int
    spent: float
    freight: float
    last_order: dt.date | None


class ResaleCustomerOut(BaseModel):
    name: str
    sales: int
    units: int
    received: float
    profit: float
    last_sale: dt.date | None


class ResaleMonthOut(BaseModel):
    month: str
    spent: float
    received: float
    profit: float
    sales: int
    units: int


class ResaleOrderItemOut(BaseModel):
    product: str
    quantity: int
    unit_cost: float
    freight_share: float  # parte do frete do pedido, pela quantidade de unidades
    total: float  # itens + parte do frete


class ResaleOrderOut(BaseModel):
    id: int
    day: dt.date
    supplier: str
    items: list[ResaleOrderItemOut]
    units: int
    freight: float
    total: float
    note: str


class ResaleSaleOut(BaseModel):
    id: int
    day: dt.date
    customer: str
    product: str
    quantity: int
    unit_price: float
    freight: float
    received: float
    cost: float
    profit: float
    unknown_cost: bool
    note: str


class ResaleSummaryOut(BaseModel):
    today: dt.date
    default_freight: float  # frete que já vem preenchido na venda
    problems: list[str]
    totals: ResaleTotalsOut
    months: list[ResaleMonthOut]
    products: list[ResaleProductOut]
    suppliers: list[ResaleSupplierOut]
    customers: list[ResaleCustomerOut]
    orders: list[ResaleOrderOut]
    sales: list[ResaleSaleOut]


class ResaleOrderItemIn(BaseModel):
    produto: str
    quantidade: int = 1
    custo_unitario: str


class ResaleOrderIn(BaseModel):
    fornecedor: str
    itens: list[ResaleOrderItemIn]
    frete: str = "0"  # do pedido inteiro
    data: dt.date | None = None
    observacao: str = ""


class ResaleSaleIn(BaseModel):
    cliente: str
    produto: str
    quantidade: int = 1
    preco_unitario: str
    frete: str | None = None  # vazio: o frete padrão (R$ 10)
    data: dt.date | None = None
    observacao: str = ""


class ResaleSavedOut(BaseModel):
    message: str
