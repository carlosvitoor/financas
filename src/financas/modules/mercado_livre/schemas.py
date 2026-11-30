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
    margin_pct: float | None   # lucro / recebido
    roi_pct: float | None      # lucro / custo
    avg_profit: float | None   # lucro médio por venda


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


class StockItemOut(BaseModel):
    name: str
    bought: int
    sold: int
    available: int
    unit_cost: float | None
    unit_expected: float | None    # recebido previsto por unidade
    stock_value: float             # disponível x custo médio
    expected_profit: float | None  # lucro previsto do disponível
    last_purchase: date | None
    last_sale: date | None


class StockTotalsOut(BaseModel):
    products: int        # com unidades disponíveis
    units: int
    value: float
    expected_profit: float | None
    out_of_stock: int    # já teve estoque e zerou
    oversold: int        # vendido mais do que entrou


class FileOut(BaseModel):
    kind: str
    name: str
    exists: bool
    modified: datetime | None


class SummaryOut(BaseModel):
    today: date
    year: int | None          # None = todo o período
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


class SaleIn(BaseModel):
    produto: str
    quantidade: int = 1
    recebido: str               # total recebido, já sem tarifas
    data: dt.date | None = None
    observacao: str = ""


class PurchaseIn(BaseModel):
    produto: str
    quantidade: int
    custo_unitario: str
    recebido_unitario: str | None = None  # quanto espera receber por unidade (opcional)
    data: dt.date | None = None
    observacao: str = ""


class SavedOut(BaseModel):
    message: str


class UploadOut(BaseModel):
    kind: str
    records: int
    problems: list[str]
