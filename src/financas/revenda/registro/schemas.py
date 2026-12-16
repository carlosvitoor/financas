"""Formato da API da Revenda. Dinheiro em reais."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel


class ResaleTotalsOut(BaseModel):
    profit: float  # recebido dos clientes - pago aos fornecedores
    for_me_units: int  # unidades que ficaram com você (cliente "Eu")
    received: float  # tudo que os clientes pagaram (produto + frete)
    freight_charged: float  # frete cobrado dos clientes
    sales: int
    units_sold: int
    orders: int
    units_ordered: int
    spent: float  # tudo que foi pago nos pedidos (itens + frete)
    freight_paid: float  # frete pago aos fornecedores
    on_hand: int  # unidades que ainda estão com você
    to_receive: float  # vendas marcadas para depois de hoje
    to_pay: float  # pedidos marcados para depois de hoje


class ResaleProductOut(BaseModel):
    name: str
    ordered: int
    sold: int
    on_hand: int


class ResaleSupplierOut(BaseModel):
    name: str
    orders: int
    units: int
    spent: float
    freight: float
    last_order: dt.date | None


class ResaleSupplierProfileOut(BaseModel):
    """Fornecedor do cadastro, com os números dos pedidos dele (id 0 = aparece em pedidos, sem cadastro)."""

    id: int
    name: str
    unit_costs: list[float]
    min_units: int
    pix_names: list[str]
    note: str
    orders: int
    units: int
    spent: float
    last_order: dt.date | None


class ResaleCustomerOut(BaseModel):
    name: str
    sales: int
    units: int
    received: float
    last_sale: dt.date | None


class ResaleMonthOut(BaseModel):
    month: str
    spent: float
    received: float
    profit: float  # recebido - pago no mês
    sales: int
    units: int


class ResaleOrderItemOut(BaseModel):
    product: str
    quantity: int
    unit_cost: float


class ResaleOrderSaleOut(BaseModel):
    """Uma venda vista pelo pedido: só as unidades que saíram dele."""

    sale_id: int
    day: dt.date
    customer: str
    units: int
    received: float
    for_me: bool
    chosen: bool


class ResaleOrderOut(BaseModel):
    id: int
    day: dt.date
    supplier: str
    items: list[ResaleOrderItemOut]
    units: int
    freight: float
    total: float
    note: str
    sold: int  # unidades vendidas a clientes (inclui vendas marcadas)
    for_me: int  # ficaram com você
    left: int  # sobraram
    received: float  # já recebido das vendas deste pedido
    to_receive: float  # das vendas marcadas para depois de hoje
    profit: float  # recebido + a receber - total do pedido
    sales: list[ResaleOrderSaleOut]


class ResaleSaleOrderOut(BaseModel):
    """De qual pedido saíram as unidades de uma venda."""

    order_id: int | None  # null: sem pedido com sobra
    units: int
    chosen: bool  # escolhido por você (false: pela ordem das datas)


class ResaleSaleOut(BaseModel):
    id: int
    day: dt.date
    customer: str
    product: str
    quantity: int
    unit_price: float
    freight: float
    received: float
    for_me: bool  # cliente "Eu"
    note: str
    order_id: int | None  # o pedido que você escolheu (null: pela ordem das datas)
    orders: list[ResaleSaleOrderOut]


class ResaleSummaryOut(BaseModel):
    today: dt.date
    default_freight: float  # frete que já vem preenchido na venda
    self_name: str  # cliente que é você mesmo ("Eu")
    product: str  # o produto dos pedidos e vendas novos ("Chaveiro")
    problems: list[str]
    totals: ResaleTotalsOut
    months: list[ResaleMonthOut]
    products: list[ResaleProductOut]
    suppliers: list[ResaleSupplierOut]
    registry: list[ResaleSupplierProfileOut]  # cadastro de fornecedores (+ os que só aparecem em pedidos)
    customers: list[ResaleCustomerOut]
    orders: list[ResaleOrderOut]  # todos, inclusive os marcados para depois de hoje
    sales: list[ResaleSaleOut]


class ResaleOrderItemIn(BaseModel):
    produto: str = "Chaveiro"  # o tipo não importa, só o custo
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
    produto: str = "Chaveiro"
    quantidade: int = 1
    preco_unitario: str = ""  # cliente "Eu" não precisa (fica zero)
    frete: str | None = None  # vazio: o frete padrão (R$ 10); cliente "Eu": zero
    data: dt.date | None = None
    observacao: str = ""
    pedido: int | None = None  # de qual pedido saiu (vazio: do mais antigo com sobra)


class ResaleSupplierIn(BaseModel):
    id: int = 0  # 0 = novo
    nome: str
    custos_unitarios: str = ""  # separados por ";" (ex.: "25; 30")
    minimo: int = 0  # pedido mínimo em unidades
    nomes_pix: str = ""  # nomes no extrato, separados por ";"
    observacao: str = ""


class ResaleSavedOut(BaseModel):
    message: str
