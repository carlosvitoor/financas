"""Revenda: pedidos aos fornecedores, vendas aos clientes e o lucro que sai disso.

Regras:
- um pedido tem um ou mais itens (produto, quantidade, custo por unidade) e um frete só;
- o frete do pedido é repartido entre os itens pela quantidade de unidades;
- custo por unidade de um produto = tudo o que foi pago nos pedidos dele (itens + parte do frete) / unidades pedidas;
- recebido de uma venda = preço por unidade x quantidade + frete cobrado do cliente;
- lucro de uma venda = recebido - quantidade x custo por unidade do produto;
- venda para o cliente "Eu" = unidades do pedido que ficaram para você: não recebe nada (preço e
  frete zerados), então o custo delas sai do lucro;
- em mãos = unidades pedidas - unidades vendidas.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ZERO = Decimal("0")
CENT = Decimal("0.01")
SELF = "Eu"  # cliente que é você mesmo: ficou com as unidades, o custo sai do lucro
PRODUCT = "Chaveiro"  # o produto: o tipo de chaveiro não importa, só quanto ele custou
PARTICLES = {"de", "da", "do", "das", "dos", "e"}


def name_key(name: str) -> str:
    """Mesmo produto/pessoa escrito com maiúsculas ou espaços diferentes."""
    return " ".join(name.split()).casefold()


def customer_name(raw: str) -> str:
    """Nome e sobrenome, como na linha do Pix: "MARIA SOUZA DE ALMEIDA" -> "Maria Almeida"."""
    words = [w for w in raw.split() if w.casefold() not in PARTICLES] or raw.split()
    if not words:
        return ""
    if is_self(words[0]) and len(words) == 1:
        return SELF
    picked = words[:1] + words[-1:] if len(words) > 1 else words
    return " ".join(w[:1].upper() + w[1:].lower() for w in picked)


def is_self(customer: str) -> bool:
    return name_key(customer) == name_key(SELF)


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
class Supplier:
    """Fornecedor cadastrado: como ele cobra (para conferir os pedidos e ler os Pix pagos a ele)."""

    id: int
    name: str
    unit_costs: tuple[Decimal, ...] = ()  # preços por unidade que ele cobra (ex.: 25 e 30)
    freight_min: Decimal = ZERO  # frete que ele cobra por pedido: de ... a ...
    freight_max: Decimal = ZERO
    min_units: int = 0  # pedido mínimo em unidades (0 = sem mínimo)
    pix_names: tuple[str, ...] = ()  # nomes que aparecem no extrato quando você paga (pode ser mais de um)
    note: str = ""  # a regra em palavras (ex.: "20+ a R$ 25; 10 a 19 a R$ 30")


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

    @property
    def for_me(self) -> bool:
        """Cliente "Eu": as unidades ficaram com você."""
        return is_self(self.customer)


@dataclass
class ProductLine:
    name: str
    ordered: int = 0
    sold: int = 0  # inclui as que ficaram com você (cliente "Eu")
    for_me: int = 0  # unidades que ficaram com você
    spent: Decimal = ZERO  # itens + frete dos pedidos
    received: Decimal = ZERO
    sold_value: Decimal = ZERO  # preço x quantidade das vendas a clientes, sem o frete
    last_order: date | None = None
    last_sale: date | None = None

    @property
    def avg_price(self) -> Decimal | None:
        """Preço médio cobrado dos clientes (o que ficou com você não entra)."""
        to_customers = self.sold - self.for_me
        return (self.sold_value / to_customers).quantize(CENT) if to_customers else None

    @property
    def on_hand(self) -> int:
        return self.ordered - self.sold

    @property
    def unit_cost(self) -> Decimal | None:
        """Custo por unidade em centavos, para mostrar. As contas usam cost_of (sem arredondar antes)."""
        return (self.spent / self.ordered).quantize(CENT) if self.ordered else None

    def cost_of(self, quantity: int) -> Decimal:
        """Custo de `quantity` unidades, arredondado só no fim."""
        return (self.spent * quantity / self.ordered).quantize(CENT) if self.ordered else ZERO

    def cost_of_next(self, quantity: int) -> Decimal:
        """Custo das próximas `quantity` unidades vendidas (depois das `sold` já vendidas).

        É a diferença entre o custo acumulado depois e antes desta venda: os centavos arredondados
        se compensam e vender tudo custa exatamente o que foi pago nos pedidos.
        """
        return self.cost_of(self.sold + quantity) - self.cost_of(self.sold)

    @property
    def stock_value(self) -> Decimal:
        return self.cost_of(max(self.on_hand, 0))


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
    profit: Decimal = ZERO  # lucro do mês (já sem o custo do que ficou com você)
    for_me_cost: Decimal = ZERO  # custo do que ficou com você no mês
    sales: int = 0  # vendas a clientes
    units: int = 0


@dataclass(frozen=True)
class SaleResult:
    sale: Sale
    cost: Decimal  # quantidade x custo por unidade
    profit: Decimal
    unknown_cost: bool  # produto sem pedido: custo ainda desconhecido


@dataclass
class ResaleReport:
    orders: list[Order]
    sales: list[SaleResult]
    products: list[ProductLine]
    suppliers: list[SupplierLine]
    customers: list[CustomerLine]
    months: list[MonthLine]
    problems: list[str] = field(default_factory=list)

    @property
    def profit(self) -> Decimal:
        """Lucro: vendas a clientes menos o custo do que ficou com você."""
        return sum((s.profit for s in self.sales), ZERO)

    @property
    def for_me(self) -> list[SaleResult]:
        return [s for s in self.sales if s.sale.for_me]

    @property
    def for_me_cost(self) -> Decimal:
        return sum((s.cost for s in self.for_me), ZERO)

    @property
    def received(self) -> Decimal:
        return sum((s.sale.received for s in self.sales), ZERO)

    @property
    def spent(self) -> Decimal:
        return sum((o.total for o in self.orders), ZERO)


def build_report(orders: list[Order], sales: list[Sale]) -> ResaleReport:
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

    results = []
    for sale in sorted(sales, key=lambda x: (x.day, x.id)):
        p = product(sale.product)
        cost = p.cost_of_next(sale.quantity)  # antes de somar esta venda em p.sold
        p.sold += sale.quantity
        result = SaleResult(sale, cost, sale.received - cost, not p.ordered)
        results.append(result)
        m = months[sale.day.strftime("%Y-%m")]
        m.profit += result.profit
        if sale.for_me:  # ficou com você: não é cliente nem venda, só custo que sai do lucro
            p.for_me += sale.quantity
            m.for_me_cost += cost
            continue
        p.received += sale.received
        p.sold_value += sale.unit_price * sale.quantity
        p.last_sale = sale.day
        c = customers.setdefault(name_key(sale.customer), CustomerLine(" ".join(sale.customer.split())))
        c.sales += 1
        c.units += sale.quantity
        c.received += sale.received
        c.profit += result.profit
        c.last_sale = sale.day
        m.received += sale.received
        m.sales += 1
        m.units += sale.quantity

    for month, line in months.items():
        line.month = month
    problems = [
        f"{p.name}: {p.sold} vendido(s) e só {p.ordered} pedido(s). Registre o pedido que falta."
        for p in products.values()
        if p.ordered and p.on_hand < 0  # produto sem nenhum pedido tem aviso próprio, abaixo
    ]
    unknown = sorted({r.sale.product for r in results if r.unknown_cost})
    if unknown:
        problems.append(f"Sem pedido registrado, o custo fica zerado e o lucro sai maior: {', '.join(unknown)}.")
    return ResaleReport(
        orders=sorted(orders, key=lambda x: (x.day, x.id), reverse=True),
        sales=sorted(results, key=lambda r: (r.sale.day, r.sale.id), reverse=True),
        products=sorted(products.values(), key=lambda p: p.name.casefold()),
        suppliers=sorted(suppliers.values(), key=lambda s: -s.spent),
        customers=sorted(customers.values(), key=lambda c: -c.received),
        months=[months[k] for k in sorted(months)],
        problems=problems,
    )
