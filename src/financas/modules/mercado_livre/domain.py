"""Números do painel de vendas: totais, mês a mês e ranking de produtos."""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financas.modules.mercado_livre.sheet import Purchase, Sale

D = Decimal


@dataclass(frozen=True)
class Totals:
    sales: int
    units: int
    cost: Decimal
    received: Decimal

    @property
    def profit(self) -> Decimal:
        return self.received - self.cost

    @property
    def margin(self) -> Decimal | None:
        """Lucro sobre o recebido."""
        return self.profit / self.received if self.received else None

    @property
    def roi(self) -> Decimal | None:
        """Lucro sobre o custo (quanto cada R$ 1 investido voltou de lucro)."""
        return self.profit / self.cost if self.cost else None


@dataclass(frozen=True)
class ProductTotals:
    name: str
    totals: Totals
    last_sale: date


@dataclass(frozen=True)
class MonthTotals:
    month: str  # "AAAA-MM"
    totals: Totals


def totals(sales: Sequence[Sale]) -> Totals:
    return Totals(
        sales=len(sales),
        units=sum(s.quantity for s in sales),
        cost=sum((s.cost for s in sales), D(0)),
        received=sum((s.received for s in sales), D(0)),
    )


def product_key(name: str) -> str:
    return _key(name)


def _key(name: str) -> str:
    """Mesmo produto escrito com maiúsculas/acentos/espaços diferentes conta junto."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(plain.split())


def by_product(sales: Sequence[Sale]) -> list[ProductTotals]:
    groups: dict[str, list[Sale]] = {}
    for sale in sales:
        groups.setdefault(_key(sale.product), []).append(sale)
    products = [
        ProductTotals(name=group[0].product, totals=totals(group), last_sale=max(s.day for s in group))
        for group in groups.values()
    ]
    return sorted(products, key=lambda p: (p.totals.profit, p.totals.received), reverse=True)


def by_month(sales: Sequence[Sale], year: int | None) -> list[MonthTotals]:
    """Os 12 meses do ano escolhido, ou do primeiro ao último mês com venda."""
    if year is not None:
        months = [f"{year}-{m:02d}" for m in range(1, 13)]
    elif sales:
        first, last = min(s.day for s in sales), max(s.day for s in sales)
        months, cursor = [], (first.year, first.month)
        while cursor <= (last.year, last.month):
            months.append(f"{cursor[0]}-{cursor[1]:02d}")
            cursor = (cursor[0] + cursor[1] // 12, cursor[1] % 12 + 1)
    else:
        months = []
    grouped: dict[str, list[Sale]] = {}
    for sale in sales:
        grouped.setdefault(f"{sale.day.year}-{sale.day.month:02d}", []).append(sale)
    return [MonthTotals(m, totals(grouped.get(m, []))) for m in months]


def in_period(sales: Sequence[Sale], year: int | None) -> list[Sale]:
    return [s for s in sales if year is None or s.day.year == year]


# -- estoque ------------------------------------------------------------------------------


@dataclass(frozen=True)
class StockItem:
    key: str
    name: str
    bought: int
    sold: int
    bought_cost: Decimal  # total pago em todas as entradas
    last_purchase: date | None
    last_sale: date | None
    expected_units: int = 0  # unidades de entradas que informaram o recebido previsto
    expected_total: Decimal = D(0)

    @property
    def available(self) -> int:
        return self.bought - self.sold

    @property
    def unit_cost(self) -> Decimal | None:
        """Custo médio de compra por unidade."""
        return (self.bought_cost / self.bought).quantize(D("0.01")) if self.bought else None

    @property
    def unit_expected(self) -> Decimal | None:
        """Quanto espera receber do ML por unidade (média das entradas que informaram)."""
        return (self.expected_total / self.expected_units).quantize(D("0.01")) if self.expected_units else None

    @property
    def stock_value(self) -> Decimal:
        """Dinheiro parado no estoque (disponível x custo médio)."""
        return max(self.available, 0) * (self.unit_cost or D(0))

    @property
    def expected_profit(self) -> Decimal | None:
        """Lucro previsto do que ainda está no estoque."""
        if self.unit_expected is None or self.unit_cost is None:
            return None
        return max(self.available, 0) * (self.unit_expected - self.unit_cost)


def stock(purchases: Sequence[Purchase], sales: Sequence[Sale]) -> list[StockItem]:
    """Disponível por produto = tudo que entrou - tudo que foi vendido (sempre, sem filtro de ano)."""
    keys: dict[str, str] = {}
    bought: dict[str, int] = {}
    cost: dict[str, Decimal] = {}
    sold: dict[str, int] = {}
    last_in: dict[str, date] = {}
    last_out: dict[str, date] = {}
    exp_units: dict[str, int] = {}
    exp_total: dict[str, Decimal] = {}
    for p in purchases:
        k = _key(p.product)
        keys.setdefault(k, p.product)
        bought[k] = bought.get(k, 0) + p.quantity
        cost[k] = cost.get(k, D(0)) + p.cost
        if p.received is not None:
            exp_units[k] = exp_units.get(k, 0) + p.quantity
            exp_total[k] = exp_total.get(k, D(0)) + p.received
        if p.day and (k not in last_in or p.day > last_in[k]):
            last_in[k] = p.day
    for s in sales:
        k = _key(s.product)
        keys.setdefault(k, s.product)
        sold[k] = sold.get(k, 0) + s.quantity
        if k not in last_out or s.day > last_out[k]:
            last_out[k] = s.day
    items = [
        StockItem(
            k,
            keys[k],
            bought.get(k, 0),
            sold.get(k, 0),
            cost.get(k, D(0)),
            last_in.get(k),
            last_out.get(k),
            exp_units.get(k, 0),
            exp_total.get(k, D(0)),
        )
        for k in keys
    ]
    return sorted(items, key=lambda i: (i.available <= 0, i.name.lower()))


class StockError(ValueError):
    """Venda que o estoque não comporta."""


def check_sale(items: Sequence[StockItem], product: str, quantity: int) -> StockItem:
    """Confere se o produto existe no estoque e tem a quantidade disponível."""
    item = next((i for i in items if i.key == _key(product)), None)
    if item is None or item.bought == 0:
        raise StockError(f"{product!r} não está no estoque. Registre a entrada dele antes de vender.")
    if quantity > item.available:
        raise StockError(f"Só há {max(item.available, 0)} unidade(s) de {item.name} no estoque.")
    return item
