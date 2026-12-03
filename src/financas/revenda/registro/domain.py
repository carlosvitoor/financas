"""Revenda: pedidos aos fornecedores, vendas aos clientes e o lucro que sai disso.

Regras:
- um pedido tem um ou mais itens (produto, quantidade, custo por unidade) e um frete só;
- o frete do pedido é repartido entre os itens pela quantidade de unidades;
- custo por unidade de um produto = tudo o que foi pago nos pedidos dele (itens + parte do frete) / unidades pedidas;
- recebido de uma venda = preço por unidade x quantidade + frete cobrado do cliente;
- lucro de uma venda = recebido - quantidade x custo por unidade do produto;
- "fiquei com": unidades de um pedido que ficaram para você (pedidas junto ou pagas com o lucro);
  o custo delas sai do lucro: sobrou no bolso = lucro das vendas - custo do que ficou para você;
- sem destino = unidades pedidas - vendidas - que ficaram para você (você não guarda estoque:
  sobra aqui é venda ou "fiquei com" que falta registrar).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ZERO = Decimal("0")
CENT = Decimal("0.01")


def name_key(name: str) -> str:
    """Mesmo produto/pessoa escrito com maiúsculas ou espaços diferentes."""
    return " ".join(name.split()).casefold()


@dataclass(frozen=True)
class OrderItem:
    """Um modelo dentro do pedido."""

    product: str
    quantity: int
    unit_cost: Decimal

    @property
    def value(self) -> Decimal:
        return self.unit_cost * self.quantity


@dataclass(frozen=True)
class Order:
    """Pedido a um fornecedor: um ou mais itens e um frete só."""

    id: int
    day: date
    supplier: str
    items: tuple[OrderItem, ...]
    freight: Decimal  # frete pago ao fornecedor pelo pedido inteiro
    note: str = ""

    @property
    def units(self) -> int:
        return sum(i.quantity for i in self.items)

    @property
    def total(self) -> Decimal:
        return sum((i.value for i in self.items), ZERO) + self.freight

    def freight_share(self, item: OrderItem) -> Decimal:
        """Parte do frete deste item, pela quantidade de unidades (sem arredondar)."""
        return self.freight * item.quantity / self.units if self.units else ZERO


@dataclass(frozen=True)
class Sale:
    """Venda a um cliente (recebida por Pix: o nome do cliente é quem fez o Pix)."""

    id: int
    day: date
    customer: str
    product: str
    quantity: int
    unit_price: Decimal
    freight: Decimal  # frete cobrado do cliente
    note: str = ""

    @property
    def received(self) -> Decimal:
        return self.unit_price * self.quantity + self.freight


@dataclass(frozen=True)
class Keep:
    """Unidades de um pedido que ficaram para você (não vendidas): o custo sai do lucro."""

    id: int
    day: date
    product: str
    quantity: int
    note: str = ""


@dataclass
class ProductLine:
    name: str
    ordered: int = 0
    sold: int = 0
    kept: int = 0  # ficaram para você
    spent: Decimal = ZERO  # itens + frete dos pedidos
    received: Decimal = ZERO
    sold_value: Decimal = ZERO  # preço x quantidade das vendas, sem o frete
    last_order: date | None = None
    last_sale: date | None = None

    @property
    def avg_price(self) -> Decimal | None:
        return (self.sold_value / self.sold).quantize(CENT) if self.sold else None

    @property
    def taken(self) -> int:
        """Unidades que já saíram: vendidas ou que ficaram para você."""
        return self.sold + self.kept

    @property
    def on_hand(self) -> int:
        """Sem destino: pedidas e ainda não vendidas nem marcadas como suas."""
        return self.ordered - self.taken

    @property
    def unit_cost(self) -> Decimal | None:
        """Custo por unidade em centavos, para mostrar. As contas usam cost_of (sem arredondar antes)."""
        return (self.spent / self.ordered).quantize(CENT) if self.ordered else None

    def cost_of(self, quantity: int) -> Decimal:
        """Custo de `quantity` unidades, arredondado só no fim."""
        return (self.spent * quantity / self.ordered).quantize(CENT) if self.ordered else ZERO

    def cost_of_next(self, quantity: int) -> Decimal:
        """Custo das próximas `quantity` unidades (depois das que já saíram, vendidas ou suas).

        É a diferença entre o custo acumulado depois e antes delas: os centavos arredondados
        se compensam e dar destino a tudo custa exatamente o que foi pago nos pedidos.
        """
        return self.cost_of(self.taken + quantity) - self.cost_of(self.taken)


@dataclass
class SupplierLine:
    name: str
    orders: int = 0
    units: int = 0
    spent: Decimal = ZERO
    freight: Decimal = ZERO
    last_order: date | None = None


@dataclass
class CustomerLine:
    name: str
    sales: int = 0
    units: int = 0
    received: Decimal = ZERO
    profit: Decimal = ZERO
    last_sale: date | None = None


@dataclass
class MonthLine:
    month: str
    spent: Decimal = ZERO  # pedidos do mês (itens + frete)
    received: Decimal = ZERO
    profit: Decimal = ZERO  # lucro das vendas do mês
    kept_cost: Decimal = ZERO  # custo do que ficou para você no mês
    sales: int = 0
    units: int = 0


@dataclass(frozen=True)
class SaleResult:
    sale: Sale
    cost: Decimal  # quantidade x custo por unidade
    profit: Decimal
    unknown_cost: bool  # produto sem pedido: custo ainda desconhecido


@dataclass(frozen=True)
class KeepResult:
    keep: Keep
    cost: Decimal  # sai do lucro
    unknown_cost: bool


@dataclass
class ResaleReport:
    orders: list[Order]
    sales: list[SaleResult]
    products: list[ProductLine]
    suppliers: list[SupplierLine]
    customers: list[CustomerLine]
    months: list[MonthLine]
    problems: list[str] = field(default_factory=list)
    kept: list[KeepResult] = field(default_factory=list)

    @property
    def profit(self) -> Decimal:
        """Lucro das vendas (antes de descontar o que ficou para você)."""
        return sum((s.profit for s in self.sales), ZERO)

    @property
    def kept_cost(self) -> Decimal:
        return sum((k.cost for k in self.kept), ZERO)

    @property
    def pocket(self) -> Decimal:
        """Sobrou no bolso: lucro das vendas - custo do que ficou para você."""
        return self.profit - self.kept_cost

    @property
    def received(self) -> Decimal:
        return sum((s.sale.received for s in self.sales), ZERO)

    @property
    def spent(self) -> Decimal:
        return sum((o.total for o in self.orders), ZERO)


def _problems(products: list[ProductLine], sales: list[SaleResult], kept: list[KeepResult]) -> list[str]:
    problems = []
    for p in products:
        if not p.ordered:
            continue  # produto sem nenhum pedido tem aviso próprio, abaixo
        if p.on_hand < 0:
            problems.append(
                f"{p.name}: {p.sold} vendido(s) e {p.kept} seu(s), mas só {p.ordered} pedido(s). "
                "Registre o pedido que falta."
                if p.kept
                else f"{p.name}: {p.sold} vendido(s) e só {p.ordered} pedido(s). Registre o pedido que falta."
            )
        elif p.on_hand > 0:
            problems.append(
                f"{p.name}: {p.on_hand} un. pedida(s) ainda sem destino. "
                "Registre a venda ou, se ficou para você, use Fiquei com."
            )
    unknown = sorted(
        {r.sale.product for r in sales if r.unknown_cost} | {k.keep.product for k in kept if k.unknown_cost}
    )
    if unknown:
        problems.append(f"Sem pedido registrado, o custo fica zerado e o lucro sai maior: {', '.join(unknown)}.")
    return problems


def build_report(orders: list[Order], sales: list[Sale], keeps: list[Keep] | None = None) -> ResaleReport:
    products: dict[str, ProductLine] = {}
    suppliers: dict[str, SupplierLine] = {}
    customers: dict[str, CustomerLine] = {}
    months: dict[str, MonthLine] = defaultdict(lambda: MonthLine(""))

    def product(name: str) -> ProductLine:
        return products.setdefault(name_key(name), ProductLine(" ".join(name.split())))

    for o in sorted(orders, key=lambda x: (x.day, x.id)):
        for item in o.items:
            p = product(item.product)
            p.ordered += item.quantity
            p.spent += item.value + o.freight_share(item)
            p.last_order = o.day
        s = suppliers.setdefault(name_key(o.supplier), SupplierLine(" ".join(o.supplier.split())))
        s.orders += 1
        s.units += o.units
        s.spent += o.total
        s.freight += o.freight
        s.last_order = o.day
        months[o.day.strftime("%Y-%m")].spent += o.total

    results: list[SaleResult] = []
    kept: list[KeepResult] = []
    # vendas e "fiquei com" na ordem em que aconteceram: o custo de cada uma é o das próximas unidades
    events: list[Sale | Keep] = sorted([*sales, *(keeps or [])], key=lambda x: (x.day, x.id))
    for event in events:
        p = product(event.product)
        cost = p.cost_of_next(event.quantity)  # antes de somar estas unidades em p.taken
        if isinstance(event, Keep):
            p.kept += event.quantity
            kept.append(KeepResult(event, cost, not p.ordered))
            months[event.day.strftime("%Y-%m")].kept_cost += cost
            continue
        sale = event
        p.sold += sale.quantity
        p.received += sale.received
        p.sold_value += sale.unit_price * sale.quantity
        p.last_sale = sale.day
        result = SaleResult(sale, cost, sale.received - cost, not p.ordered)
        results.append(result)
        c = customers.setdefault(name_key(sale.customer), CustomerLine(" ".join(sale.customer.split())))
        c.sales += 1
        c.units += sale.quantity
        c.received += sale.received
        c.profit += result.profit
        c.last_sale = sale.day
        m = months[sale.day.strftime("%Y-%m")]
        m.received += sale.received
        m.profit += result.profit
        m.sales += 1
        m.units += sale.quantity

    for month, line in months.items():
        line.month = month
    return ResaleReport(
        orders=sorted(orders, key=lambda x: (x.day, x.id), reverse=True),
        sales=sorted(results, key=lambda r: (r.sale.day, r.sale.id), reverse=True),
        products=sorted(products.values(), key=lambda p: p.name.casefold()),
        suppliers=sorted(suppliers.values(), key=lambda s: -s.spent),
        customers=sorted(customers.values(), key=lambda c: -c.received),
        months=[months[k] for k in sorted(months)],
        problems=_problems(list(products.values()), results, kept),
        kept=sorted(kept, key=lambda k: (k.keep.day, k.keep.id), reverse=True),
    )
