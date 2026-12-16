"""Casos de uso da revenda: registrar pedido, registrar venda, apagar e montar o relatório."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from financas.core.errors import AppError
from financas.core.money import parse_money
from financas.revenda.registro.domain import (
    PRODUCT,
    SELF,
    ZERO,
    Order,
    OrderItem,
    ResaleReport,
    Sale,
    Supplier,
    build_report,
    customer_name,
    is_self,
    name_key,
)
from financas.revenda.registro.store import ResaleStore

DEFAULT_SALE_FREIGHT = Decimal("10.00")  # frete que você cobra de todo cliente


class InvalidRecordError(AppError):
    """Pedido ou venda com dado faltando ou inválido."""

    code = "invalid_input"
    http_status = 422


class RecordNotFoundError(AppError):
    code = "not_found"
    http_status = 404


def _text(value: str, label: str) -> str:
    cleaned = " ".join((value or "").split())
    if not cleaned:
        raise InvalidRecordError(f"Informe o {label}.")
    return cleaned


def _quantity(value: int) -> int:
    if value < 1:
        raise InvalidRecordError("A quantidade deve ser maior que zero.")
    return value


def _money(value: object, label: str) -> Decimal:
    try:
        amount = parse_money(value)
    except ValueError:
        raise InvalidRecordError(f"Valor de {label} inválido. Use, por exemplo, 12,50.") from None
    if amount < 0:
        raise InvalidRecordError(f"O {label} não pode ser negativo.")
    return amount


def _br(value: Decimal) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def check_rule(supplier: Supplier, order: Order) -> None:
    """O pedido segue a regra do fornecedor: preço por unidade (se ele tem tabela), frete e mínimo."""
    if supplier.unit_costs:
        wrong = sorted({i.unit_cost for i in order.items} - set(supplier.unit_costs))
        if wrong:
            allowed = " ou ".join(_br(c) for c in supplier.unit_costs)
            raise InvalidRecordError(f"{supplier.name} cobra {allowed} por unidade, não {_br(wrong[0])}.")
    if not supplier.freight_min <= order.freight <= supplier.freight_max:
        span = (
            _br(supplier.freight_min)
            if supplier.freight_min == supplier.freight_max
            else f"de {_br(supplier.freight_min)} a {_br(supplier.freight_max)}"
        )
        raise InvalidRecordError(f"O frete de {supplier.name} é {span}, não {_br(order.freight)}.")
    if order.units < supplier.min_units:
        raise InvalidRecordError(
            f"O pedido mínimo de {supplier.name} é {supplier.min_units} un. (este tem {order.units})."
        )


def _split(text: str) -> list[str]:
    """Lista digitada separada por ponto e vírgula ou quebra de linha (a vírgula é decimal)."""
    return [part.strip() for part in (text or "").replace("\n", ";").split(";") if part.strip()]


class ResaleService:
    def __init__(self, store: ResaleStore, today: date) -> None:
        self.store = store
        self.today = today

    def _day(self, day: date | None, *, future: bool = False) -> date:
        """Venda só até hoje; pedido pode ter data futura (pedido combinado para um dia)."""
        if day and day > self.today and not future:
            raise InvalidRecordError("A data não pode ser no futuro.")
        return day or self.today

    def report(self) -> ResaleReport:
        return build_report(*self.store.load())

    def add_order(
        self,
        supplier: str,
        items: list[tuple[str, int, object]],
        freight: object,
        day: date | None = None,
        note: str = "",
        order_id: int = 0,
    ) -> Order:
        """items: (produto, quantidade, custo por unidade). O fornecedor precisa estar cadastrado e o
        pedido seguir a regra dele (preço, frete e mínimo). order_id: altera esse pedido."""
        if not items:
            raise InvalidRecordError("Inclua pelo menos um item no pedido.")
        parsed = tuple(
            OrderItem(_text(product or PRODUCT, "produto"), _quantity(quantity), _money(cost, "custo por unidade"))
            for product, quantity, cost in items
        )
        if len({(name_key(i.product), i.unit_cost) for i in parsed}) < len(parsed):
            raise InvalidRecordError("O mesmo custo aparece duas vezes no pedido: junte as quantidades.")
        order = Order(
            order_id,
            self._day(day, future=True),
            self._supplier(_text(supplier, "fornecedor")).name,
            parsed,
            _money(freight or "0", "frete"),
            note.strip(),
        )
        check_rule(self._supplier(order.supplier), order)
        return self._saved(self.store.save_order(order), "Pedido")

    def _supplier(self, name: str) -> Supplier:
        found = next((s for s in self.store.suppliers() if name_key(s.name) == name_key(name)), None)
        if found is None:
            raise InvalidRecordError(f"{name} não está no cadastro: cadastre em Fornecedores antes do pedido.")
        return found

    @staticmethod
    def _saved(record, label: str):
        if record is None:
            raise RecordNotFoundError(f"{label} não encontrado (talvez já tenha sido apagado).")
        return record

    def add_sale(
        self,
        customer: str,
        product: str,
        quantity: int,
        unit_price: object = "",
        freight: object | None = None,
        day: date | None = None,
        note: str = "",
        sale_id: int = 0,
    ) -> Sale:
        """Cliente "Eu": ficou com você. Só a quantidade importa; preço e frete são zero (o custo sai do lucro).

        O cliente fica com nome e sobrenome (como na linha do Pix). sale_id: altera essa venda.
        """
        name = customer_name(_text(customer, "cliente"))
        if is_self(name):
            name, price, charged = SELF, ZERO, ZERO
        else:
            if unit_price is None or not str(unit_price).strip():
                raise InvalidRecordError("Informe o preço por unidade.")
            price = _money(unit_price, "preço por unidade")
            charged = DEFAULT_SALE_FREIGHT if freight is None or freight == "" else _money(freight, "frete")
        sale = Sale(
            sale_id,
            self._day(day),
            name,
            _text(product or PRODUCT, "produto"),
            _quantity(quantity),
            price,
            charged,
            note.strip(),
        )
        return self._saved(self.store.save_sale(sale), "Venda")

    def suppliers(self) -> list[Supplier]:
        return sorted(self.store.suppliers(), key=lambda s: s.name.casefold())

    def save_supplier(
        self,
        name: str,
        unit_costs: str = "",
        freight_min: object = "",
        freight_max: object = "",
        min_units: int = 0,
        pix_names: str = "",
        note: str = "",
        supplier_id: int = 0,
    ) -> tuple[Supplier, str | None]:
        """Cadastra ou altera um fornecedor. Mudar o nome muda também nos pedidos dele."""
        name = _text(name, "nome do fornecedor")
        others = [s for s in self.store.suppliers() if s.id != supplier_id]
        if any(name_key(s.name) == name_key(name) for s in others):
            raise InvalidRecordError(f"Já existe um fornecedor chamado {name}.")
        if supplier_id and len(others) == len(self.store.suppliers()):
            raise RecordNotFoundError("Fornecedor não encontrado (talvez já tenha sido apagado).")
        costs = tuple(sorted({_money(c, "custo por unidade") for c in _split(unit_costs)}))
        low = _money(freight_min or "0", "frete mínimo")
        high = _money(freight_max or "0", "frete máximo") if str(freight_max or "").strip() else low
        if high < low:
            raise InvalidRecordError("O frete máximo não pode ser menor que o mínimo.")
        if min_units < 0:
            raise InvalidRecordError("O pedido mínimo não pode ser negativo.")
        pix = tuple(dict.fromkeys(" ".join(n.upper().split()) for n in _split(pix_names)))
        supplier = Supplier(supplier_id, name, costs, low, high, min_units, pix, note.strip())
        return self.store.save_supplier(supplier)

    def remove(self, kind: str, record_id: int) -> None:
        if not self.store.remove(kind, record_id):
            raise RecordNotFoundError("Registro não encontrado (talvez já tenha sido apagado).")
