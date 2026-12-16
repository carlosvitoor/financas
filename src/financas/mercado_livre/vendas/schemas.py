"""Formato da API do Mercado Livre. Dinheiro em reais."""

from __future__ import annotations

import datetime as dt
from datetime import date, datetime

from pydantic import BaseModel


class TotalsOut(BaseModel):
    sales: int
    units: int
    cost: float
    received: float
    profit: float
    margin_pct: float | None  # lucro / recebido
    roi_pct: float | None  # lucro / custo
    avg_profit: float | None  # lucro médio por venda


class MonthOut(BaseModel):
    month: str
    sales: int
    cost: float
    received: float
    profit: float


class ProductOut(BaseModel):
    name: str
    sales: int
    units: int
    cost: float
    received: float
    profit: float
    margin_pct: float | None
    last_sale: date


class SaleOut(BaseModel):
    row: int
    day: date
    product: str
    quantity: int
    cost: float
    received: float
    profit: float
    note: str
    release: date | None = None  # dia em que o dinheiro libera, se não for o da venda
    paid_on: date | None = None  # release ou o dia da venda


class StockLotOut(BaseModel):
    """Unidades que restam de uma importação, pelo que custaram."""

    importacao: int | None
    quantity: int
    unit_cost: float
    old: bool  # estoque antigo, já pago


class StockItemOut(BaseModel):
    name: str
    bought: int
    sold: int
    available: int
    lots: list[StockLotOut]  # o que resta, do mais antigo (sai primeiro) para o mais novo
    unit_expected: float | None  # recebido previsto por unidade
    stock_value: float  # o que custaram as unidades que restam
    expected_profit: float | None  # lucro previsto do disponível
    last_purchase: date | None
    last_sale: date | None
    old_units: int = 0  # unidades do estoque antigo (custo zero)
    old_unit_paid: float | None = None  # quanto cada uma custou, só para consulta


class StockTotalsOut(BaseModel):
    products: int  # com unidades disponíveis
    units: int
    value: float
    expected_profit: float | None
    out_of_stock: int  # já teve estoque e zerou
    oversold: int  # vendido mais do que entrou


class ImportItemOut(BaseModel):
    product: str
    quantity: int
    cost: float  # produto, total da linha
    freight: float
    tax: float
    full_cost: float
    unit_cost: float  # custo final por unidade
    personal: bool = False  # item seu: fora do estoque e dos totais


class ImportOut(BaseModel):
    id: int | None  # número da importação
    day: date | None
    units: int
    products: float
    freight: float
    tax: float
    total: float
    personal: float  # parte da importação que foi de itens seus (fora do total)
    items: list[ImportItemOut]


class ImportStatsOut(BaseModel):
    count: int
    units: int
    products: float
    freight: float
    tax: float
    total: float
    taxed: int  # importações com imposto lançado (as médias de imposto usam só elas)
    tax_per_import: float | None
    tax_per_unit: float | None
    freight_per_import: float | None
    freight_per_unit: float | None
    extra_per_unit: float | None  # frete médio + imposto médio por unidade
    tax_rate_pct: float | None  # imposto sobre o valor dos produtos


class CashEventOut(BaseModel):
    day: date
    direction: str  # entrada | saida
    kind: str  # importacao | liberacao
    label: str
    detail: str
    amount: float


class CashMonthOut(BaseModel):
    month: str
    came_in: float
    went_out: float
    balance: float
    sold: TotalsOut  # vendas feitas no mês (lucro do mês)
    pending: float  # vendido no mês, liberando depois
    events: list[CashEventOut]
    sales: list[SaleOut]


class CapitalOut(BaseModel):
    invested: float
    recovered: float
    to_receive: float
    stock_value: float
    profit: float
    missing: float  # quanto falta voltar para pagar o investido
    progress_pct: float | None


class EfficiencyOut(BaseModel):
    id: int | None
    day: date | None
    units: int
    products: float
    freight: float
    tax: float
    freight_pct: float | None  # frete / valor dos produtos
    tax_pct: float | None  # imposto / valor dos produtos
    extra_per_unit: float
    heavy: bool  # frete acima de 50% do produto


class TurnoverOut(BaseModel):
    name: str
    available: int
    next_cost: float | None  # quanto custou a próxima unidade a sair
    unit_expected: float | None
    stock_value: float
    first_in: date | None
    days: int | None  # dias parado (desde a entrada mais antiga)
    share_pct: float | None  # parte do capital parado


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class AnalysisOut(BaseModel):
    capital: CapitalOut
    efficiency: list[EfficiencyOut]
    turnover: list[TurnoverOut]
    days_to_sell: float | None  # média de dias entre a entrada e a venda
    insights: list[InsightOut]


class FileOut(BaseModel):
    kind: str
    name: str
    exists: bool
    modified: datetime | None


class SummaryOut(BaseModel):
    today: date
    year: int | None  # None = todo o período
    years: list[int]
    files: list[FileOut]
    problems: list[str]
    totals: TotalsOut
    months: list[MonthOut]
    products: list[ProductOut]
    recent: list[SaleOut]
    losses: int
    best_month: MonthOut | None
    stock: list[StockItemOut]
    stock_totals: StockTotalsOut
    imports: list[ImportOut]
    import_stats: ImportStatsOut
    cash: list[CashMonthOut]  # de dez/2026 até o último mês com movimento (ou o atual)
    to_receive: float  # vendido e ainda não liberado (a partir de hoje)
    analysis: AnalysisOut


class SaleIn(BaseModel):
    produto: str
    quantidade: int = 1
    recebido: str  # total recebido, já sem tarifas
    data: dt.date | None = None
    observacao: str = ""
    recebimento: dt.date | None = None  # dia em que o dinheiro libera (em branco = dia da venda)


class ReleaseIn(BaseModel):
    linha: int  # linha da venda na planilha (SaleOut.row)
    produto: str  # confere se a linha ainda é a mesma venda
    recebimento: dt.date  # novo dia em que o dinheiro libera


class ImportItemIn(BaseModel):
    produto: str
    quantidade: int
    custo_unitario: str = "0"  # em reais, por unidade
    recebido_unitario: str | None = None  # quanto espera receber por unidade (opcional)
    pessoal: bool = False  # item seu: divide frete e imposto, mas não entra no estoque


class ImportIn(BaseModel):
    itens: list[ImportItemIn]
    frete: str | None = None  # total da importação
    imposto: str | None = None  # total da importação
    data: dt.date | None = None
    observacao: str = ""


class TaxIn(BaseModel):
    importacao: int  # número da importação
    valor: str  # imposto pago, total da importação


class SavedOut(BaseModel):
    message: str


class UploadOut(BaseModel):
    kind: str
    records: int
    problems: list[str]
