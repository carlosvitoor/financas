"""Revenda: pedidos aos fornecedores, vendas aos clientes e o lucro que sai disso.

Regras:
- um pedido tem um ou mais itens (produto, quantidade, custo por unidade) e um frete só;
- recebido de uma venda = preço por unidade x quantidade + frete cobrado do cliente;
- lucro = recebido dos clientes - pago aos fornecedores (itens + frete). Só fatos: sem custo médio nem custo
  estimado por venda, porque não se sabe de qual pedido saiu cada unidade;
- venda para o cliente "Eu" = unidades que ficaram com você: não recebe nada (preço e frete zerados);
- em mãos = unidades pedidas - unidades vendidas;
- pedido ou venda com data futura está marcado: aparece como a pagar ou a receber e só vira fato no dia.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ZERO = Decimal("0")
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


@dataclass(frozen=True)
class Supplier:
    """Fornecedor cadastrado: como ele cobra (para conferir os pedidos e ler os Pix pagos a ele)."""

    id: int
    name: str
    unit_costs: tuple[Decimal, ...] = ()  # preços por unidade que ele cobra (ex.: 25 e 30)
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
    order_id: int | None = None  # de qual pedido saiu; None = o mais antigo que ainda tem sobra

    @property
    def received(self) -> Decimal:
        return self.unit_price * self.quantity + self.freight

    @property
    def for_me(self) -> bool:
        """Cliente "Eu": as unidades ficaram com você."""
        return is_self(self.customer)


@dataclass(frozen=True)
class Part:
    """Unidades de uma venda que saíram de um pedido (uma venda pode pegar o fim de um e o começo de outro)."""

    sale: Sale
    order_id: int | None  # None: não há pedido com sobra
    units: int
    received: Decimal  # o preço dessas unidades; o frete cobrado vai inteiro na primeira parte
    chosen: bool  # o pedido foi escolhido por você (False: pela ordem das datas)


def _with_money(taken: list[tuple[Sale, int | None, int, bool]]) -> list[Part]:
    """Quanto cada parte recebeu: o preço das unidades dela; o frete da venda conta uma vez só."""
    parts: list[Part] = []
    seen: set[int] = set()
    for sale, order_id, units, chosen in taken:
        freight = ZERO if sale.id in seen else sale.freight
        seen.add(sale.id)
        parts.append(Part(sale, order_id, units, sale.unit_price * units + freight, chosen))
    return parts


def link(orders: list[Order], sales: list[Sale]) -> list[Part]:
    """De qual pedido saiu cada venda: primeiro as que você escolheu; as outras, do pedido mais antigo com sobra."""
    orders = sorted(orders, key=lambda o: (o.day, o.id))
    sales = sorted(sales, key=lambda s: (s.day, s.id))
    left: dict[tuple[int, str], int] = defaultdict(int)
    for o in orders:
        for i in o.items:
            left[o.id, name_key(i.product)] += i.quantity
    missing = {s.id: s.quantity for s in sales}
    taken: list[tuple[Sale, int | None, int, bool]] = []

    def take(sale: Sale, order_id: int, chosen: bool) -> None:
        key = (order_id, name_key(sale.product))
        units = min(missing[sale.id], left.get(key, 0))
        if units > 0:
            left[key] -= units
            missing[sale.id] -= units
            taken.append((sale, order_id, units, chosen))

    for s in sales:
        if s.order_id is not None:
            take(s, s.order_id, True)
    for s in sales:
        for o in orders:
            take(s, o.id, False)
        if missing[s.id] > 0:
            taken.append((s, None, missing[s.id], False))
    return _with_money(taken)


@dataclass
class OrderResult:
    """O que aconteceu com um pedido: vendeu, sobrou, recebeu e lucrou."""

    order: Order
    parts: list[Part]
    today: date | None = None

    @property
    def sold(self) -> int:
        return sum(p.units for p in self.parts if not p.sale.for_me)

    @property
    def for_me(self) -> int:
        return sum(p.units for p in self.parts if p.sale.for_me)

    @property
    def left(self) -> int:
        return self.order.units - self.sold - self.for_me

    @property
    def to_receive(self) -> Decimal:
        """Das vendas marcadas para depois de hoje."""
        return sum((p.received for p in self.parts if self.today and p.sale.day > self.today), ZERO)

    @property
    def received(self) -> Decimal:
        return sum((p.received for p in self.parts), ZERO) - self.to_receive

    @property
    def profit(self) -> Decimal:
        """Tudo que as vendas do pedido rendem (recebido + a receber) menos o que ele custou."""
        return self.received + self.to_receive - self.order.total


@dataclass
class ProductLine:
    name: str
    ordered: int = 0
    sold: int = 0  # inclui as que ficaram com você (cliente "Eu")

    @property
    def on_hand(self) -> int:
        return self.ordered - self.sold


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
    last_sale: date | None = None


@dataclass
class MonthLine:
    month: str
    spent: Decimal = ZERO  # pedidos do mês (itens + frete)
    received: Decimal = ZERO
    sales: int = 0  # vendas a clientes
    units: int = 0

    @property
    def profit(self) -> Decimal:
        return self.received - self.spent


@dataclass
class ResaleReport:
    orders: list[Order]
    sales: list[Sale]
    products: list[ProductLine]
    suppliers: list[SupplierLine]
    customers: list[CustomerLine]
    months: list[MonthLine]
    problems: list[str] = field(default_factory=list)
    next_orders: list[Order] = field(default_factory=list)  # marcados: ainda vai pagar
    next_sales: list[Sale] = field(default_factory=list)  # marcadas: ainda vai receber
    parts: list[Part] = field(default_factory=list)  # de qual pedido saiu cada venda (inclui o marcado)
    by_order: dict[int, OrderResult] = field(default_factory=dict)

    @property
    def profit(self) -> Decimal:
        """O que entrou menos o que saiu."""
        return self.received - self.spent

    @property
    def for_me(self) -> list[Sale]:
        return [s for s in self.sales if s.for_me]

    @property
    def received(self) -> Decimal:
        return sum((s.received for s in self.sales), ZERO)

    @property
    def spent(self) -> Decimal:
        return sum((o.total for o in self.orders), ZERO)


def build_report(orders: list[Order], sales: list[Sale], today: date | None = None) -> ResaleReport:
    """Com `today`, o que tem data futura fica só em next_orders/next_sales: não é dinheiro pago nem recebido."""
    parts = link(orders, sales)
    by_order = {o.id: OrderResult(o, [p for p in parts if p.order_id == o.id], today) for o in orders}
    next_orders = sorted((o for o in orders if today and o.day > today), key=lambda x: (x.day, x.id))
    next_sales = sorted((s for s in sales if today and s.day > today), key=lambda x: (x.day, x.id))
    orders = [o for o in orders if o not in next_orders]
    sales = [s for s in sales if s not in next_sales]
    products: dict[str, ProductLine] = {}
    suppliers: dict[str, SupplierLine] = {}
    customers: dict[str, CustomerLine] = {}
    months: dict[str, MonthLine] = defaultdict(lambda: MonthLine(""))

    def product(name: str) -> ProductLine:
        return products.setdefault(name_key(name), ProductLine(" ".join(name.split())))

    for o in sorted(orders, key=lambda x: (x.day, x.id)):
        for item in o.items:
            product(item.product).ordered += item.quantity
        s = suppliers.setdefault(name_key(o.supplier), SupplierLine(" ".join(o.supplier.split())))
        s.orders += 1
        s.units += o.units
        s.spent += o.total
        s.freight += o.freight
        s.last_order = o.day
        months[o.day.strftime("%Y-%m")].spent += o.total

    for sale in sorted(sales, key=lambda x: (x.day, x.id)):
        product(sale.product).sold += sale.quantity
        if sale.for_me:  # ficou com você: não é cliente nem venda
            continue
        c = customers.setdefault(name_key(sale.customer), CustomerLine(" ".join(sale.customer.split())))
        c.sales += 1
        c.units += sale.quantity
        c.received += sale.received
        c.last_sale = sale.day
        m = months[sale.day.strftime("%Y-%m")]
        m.received += sale.received
        m.sales += 1
        m.units += sale.quantity

    for month, line in months.items():
        line.month = month
    # vender antes de o pedido chegar é normal: o pedido marcado também conta
    coming: dict[str, int] = defaultdict(int)
    for o in next_orders:
        for item in o.items:
            coming[name_key(item.product)] += item.quantity
    problems = [
        f"{p.name}: {p.sold} vendido(s) e só {p.ordered + coming[k]} pedido(s). Registre o pedido que falta."
        for k, p in products.items()
        if p.ordered + coming[k] and p.on_hand + coming[k] < 0  # sem nenhum pedido tem aviso próprio, abaixo
    ]
    unknown = sorted(p.name for k, p in products.items() if not p.ordered + coming[k])
    if unknown:
        problems.append(f"Vendido sem pedido registrado, o lucro sai maior: {', '.join(unknown)}.")
    return ResaleReport(
        orders=sorted(orders, key=lambda x: (x.day, x.id), reverse=True),
        sales=sorted(sales, key=lambda x: (x.day, x.id), reverse=True),
        products=sorted(products.values(), key=lambda p: p.name.casefold()),
        suppliers=sorted(suppliers.values(), key=lambda s: -s.spent),
        customers=sorted(customers.values(), key=lambda c: -c.received),
        months=[months[k] for k in sorted(months)],
        problems=problems,
        next_orders=next_orders,
        next_sales=next_sales,
        parts=parts,
        by_order=by_order,
    )
