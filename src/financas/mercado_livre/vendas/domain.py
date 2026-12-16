"""Números do Mercado Livre: vendas (totais, mês a mês, ranking), estoque, importações e o mês de caixa."""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financas.mercado_livre.vendas.sheet import Purchase, Sale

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
class Lot:
    """Unidades de um produto que vieram juntas, pelo que custaram de verdade (com frete e imposto)."""

    quantity: int
    cost: Decimal  # total do lote
    order: int | None = None  # número da importação
    old: bool = False  # estoque antigo, já pago (custo zero)

    @property
    def unit_cost(self) -> Decimal:
        return (self.cost / self.quantity).quantize(D("0.01"))

    def without(self, units: int) -> Lot:
        """O que resta do lote depois de vender `units` (o custo vendido + o que resta = o pago, sem sobra)."""
        sold = (self.cost * units / self.quantity).quantize(D("0.01"))
        return Lot(self.quantity - units, self.cost - sold, self.order, self.old)


def take(lots: Sequence[Lot], units: int) -> list[Lot]:
    """O que resta dos lotes depois de saírem `units`, sempre do lote mais antigo para o mais novo."""
    left = []
    for lot in lots:
        used = min(units, lot.quantity)
        units -= used
        if used < lot.quantity:
            left.append(lot.without(used))
    return left


@dataclass(frozen=True)
class StockItem:
    key: str
    name: str
    bought: int
    sold: int
    lots: tuple[Lot, ...]  # o que ainda está no estoque, do mais antigo para o mais novo
    last_purchase: date | None
    last_sale: date | None
    unit_expected: Decimal | None = None  # quanto espera receber do ML por unidade (a última entrada que informou)
    old_units: int = 0  # unidades do estoque antigo (custo zero)
    old_paid: Decimal = D(0)  # quanto o estoque antigo custou, só para consulta

    @property
    def available(self) -> int:
        return self.bought - self.sold

    @property
    def next_cost(self) -> Decimal | None:
        """Quanto custou a próxima unidade a sair, com frete e imposto."""
        return self.lots[0].unit_cost if self.lots else None

    def cost_of(self, quantity: int) -> Decimal:
        """Quanto custaram de verdade as próximas `quantity` unidades a sair."""
        return self.stock_value - sum((lot.cost for lot in take(self.lots, quantity)), D(0))

    @property
    def old_unit_paid(self) -> Decimal | None:
        """Quanto cada unidade do estoque antigo custou (anotação; não entra em conta nenhuma)."""
        return (self.old_paid / self.old_units).quantize(D("0.01")) if self.old_units else None

    @property
    def stock_value(self) -> Decimal:
        """Dinheiro parado no estoque (o que custaram as unidades que restam)."""
        return sum((lot.cost for lot in self.lots), D(0))

    @property
    def expected_profit(self) -> Decimal | None:
        """Lucro previsto do que ainda está no estoque."""
        if self.unit_expected is None:
            return None
        return max(self.available, 0) * self.unit_expected - self.stock_value


def stock(purchases: Sequence[Purchase], sales: Sequence[Sale]) -> list[StockItem]:
    """Disponível por produto = tudo que entrou - tudo que foi vendido (sempre, sem filtro de ano)."""
    keys: dict[str, str] = {}
    bought: dict[str, int] = {}
    lots: dict[str, list[Lot]] = {}
    sold: dict[str, int] = {}
    last_in: dict[str, date] = {}
    last_out: dict[str, date] = {}
    expected: dict[str, Decimal] = {}
    old_units: dict[str, int] = {}
    old_paid: dict[str, Decimal] = {}
    for p in sorted(purchases, key=lambda p: (not p.old, p.day or date.min, p.row)):  # o antigo sai primeiro
        if p.personal:
            continue  # item seu: não é estoque
        k = _key(p.product)
        keys.setdefault(k, p.product)
        bought[k] = bought.get(k, 0) + p.quantity
        lots.setdefault(k, []).append(Lot(p.quantity, p.full_cost, p.order, p.old))
        if p.old:
            old_units[k] = old_units.get(k, 0) + p.quantity
            old_paid[k] = old_paid.get(k, D(0)) + p.cost
        if p.received is not None:
            expected[k] = (p.received / p.quantity).quantize(D("0.01"))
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
            tuple(take(lots.get(k, []), sold.get(k, 0))),
            last_in.get(k),
            last_out.get(k),
            expected.get(k),
            old_units.get(k, 0),
            old_paid.get(k, D(0)),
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


# -- importações: frete e imposto divididos entre os produtos ---------------------------------

CENT = D("0.01")


def split(total: Decimal, weights: Sequence[Decimal]) -> list[Decimal]:
    """Divide um valor em partes proporcionais aos pesos (custo de cada produto); se todos os pesos
    forem zero (produtos que custaram R$ 0), divide igual. Os centavos do arredondamento vão para a
    última parte, para a soma bater com o pago."""
    if not weights:
        return []
    if not any(weights):
        weights = [D(1)] * len(weights)
    base = sum(weights, D(0))
    parts = [(total * w / base).quantize(CENT) for w in weights[:-1]]
    return [*parts, total - sum(parts, D(0))]


@dataclass(frozen=True)
class Import:
    """Uma importação: as linhas do estoque com o mesmo número (sem número: as do mesmo dia).

    Os totais são só do que é para venda; itens pessoais dividem frete e imposto, mas ficam de fora.
    """

    id: int | None
    day: date | None
    items: tuple[Purchase, ...]  # todas as linhas, inclusive as pessoais

    @property
    def for_sale(self) -> tuple[Purchase, ...]:
        return tuple(p for p in self.items if not p.personal)

    @property
    def personal(self) -> Decimal:
        """Quanto da importação foi de itens seus (produto + a parte do frete e do imposto)."""
        return sum((p.full_cost for p in self.items if p.personal), D(0))

    def _sum(self, attr: str) -> Decimal:
        return sum((getattr(p, attr) for p in self.for_sale), D(0))

    @property
    def products(self) -> Decimal:
        return self._sum("cost")

    @property
    def freight(self) -> Decimal:
        return self._sum("freight")

    @property
    def tax(self) -> Decimal:
        return self._sum("tax")

    @property
    def total(self) -> Decimal:
        return self.products + self.freight + self.tax

    @property
    def units(self) -> int:
        return sum(p.quantity for p in self.for_sale)


def imports(purchases: Sequence[Purchase]) -> list[Import]:
    """Agrupa as entradas do estoque pelo número da importação (linhas antigas sem número: pelo dia),
    da mais nova para a mais velha. O estoque antigo não é importação: fica de fora."""
    groups: dict[tuple, list[Purchase]] = {}
    for p in purchases:
        if p.old:
            continue
        groups.setdefault(("n", p.order) if p.order is not None else ("d", p.day), []).append(p)
    found = [Import(g[0].order, g[0].day, tuple(g)) for g in groups.values() if any(not p.personal for p in g)]
    return sorted(found, key=lambda i: (i.day or date.min, i.id or 0), reverse=True)


@dataclass(frozen=True)
class ImportStats:
    count: int
    units: int
    products: Decimal
    freight: Decimal
    tax: Decimal

    @property
    def total(self) -> Decimal:
        return self.products + self.freight + self.tax

    def per_import(self, value: Decimal) -> Decimal | None:
        return (value / self.count).quantize(CENT) if self.count else None

    def per_unit(self, value: Decimal) -> Decimal | None:
        return (value / self.units).quantize(CENT) if self.units else None

    # Médias de imposto só com as importações que já têm imposto lançado (as que esperam o imposto
    # puxariam a média para baixo). Percentual: só as que também tiveram produto pago (R$ 0 distorce).
    taxed_count: int = 0
    taxed_units: int = 0
    paid_products: Decimal = D(0)
    paid_tax: Decimal = D(0)

    @property
    def untaxed(self) -> int:
        return self.count - self.taxed_count

    @property
    def tax_per_import(self) -> Decimal | None:
        return (self.tax / self.taxed_count).quantize(CENT) if self.taxed_count else None

    @property
    def tax_per_unit(self) -> Decimal | None:
        return (self.tax / self.taxed_units).quantize(CENT) if self.taxed_units else None

    @property
    def tax_rate(self) -> Decimal | None:
        return self.paid_tax / self.paid_products if self.paid_products else None


def import_stats(found: Sequence[Import]) -> ImportStats:
    taxed = [i for i in found if i.tax]
    paid = [i for i in taxed if i.products]
    return ImportStats(
        count=len(found),
        units=sum(i.units for i in found),
        products=sum((i.products for i in found), D(0)),
        freight=sum((i.freight for i in found), D(0)),
        tax=sum((i.tax for i in found), D(0)),
        taxed_count=len(taxed),
        taxed_units=sum(i.units for i in taxed),
        paid_products=sum((i.products for i in paid), D(0)),
        paid_tax=sum((i.tax for i in paid), D(0)),
    )


# -- mês de caixa ---------------------------------------------------------------------------

ENTRADA, SAIDA = "entrada", "saida"


@dataclass(frozen=True)
class CashEvent:
    day: date
    direction: str  # ENTRADA | SAIDA
    kind: str  # importacao | liberacao (dinheiro de venda que libera)
    label: str
    detail: str
    amount: Decimal  # sempre positivo


@dataclass(frozen=True)
class CashMonth:
    month: str  # AAAA-MM
    events: list[CashEvent]  # o que entrou e saiu no mês
    sales: list[Sale]  # vendas feitas no mês (o lucro conta aqui, mesmo que o dinheiro libere depois)

    def total(self, direction: str) -> Decimal:
        return sum((e.amount for e in self.events if e.direction == direction), D(0))

    @property
    def balance(self) -> Decimal:
        return self.total(ENTRADA) - self.total(SAIDA)

    @property
    def sales_totals(self) -> Totals:
        return totals(self.sales)

    def pending(self) -> list[Sale]:
        """Vendas do mês cujo dinheiro libera depois do fim do mês."""
        return [s for s in self.sales if _month(s.paid_on) > self.month]


def _month(day: date) -> str:
    return f"{day.year}-{day.month:02d}"


def cash_month(month: str, found: Sequence[Import], sales: Sequence[Sale]) -> CashMonth:
    """Sai: cada importação no dia da compra (produtos + frete + imposto). Entra: o dinheiro de cada venda
    no dia em que libera. As vendas feitas no mês vão à parte, com o lucro."""
    events = []
    for i in found:
        if i.day and _month(i.day) == month:
            names = ", ".join(f"{p.quantity}x {p.product}" for p in i.for_sale)
            label = f"Importação #{i.id}" if i.id else "Importação"
            events.append(CashEvent(i.day, SAIDA, "importacao", label, names, i.total))
    for s in sales:
        if _month(s.paid_on) == month:
            detail = f"venda de {s.day:%d/%m/%Y}" if s.paid_on != s.day else "venda do dia"
            events.append(CashEvent(s.paid_on, ENTRADA, "liberacao", f"{s.quantity}x {s.product}", detail, s.received))
    events.sort(key=lambda e: (e.day, e.direction != ENTRADA, -e.amount))
    sold = sorted((s for s in sales if _month(s.day) == month), key=lambda s: (s.day, s.row))
    return CashMonth(month, events, sold)
