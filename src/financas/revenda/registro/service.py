"""Casos de uso da revenda: registrar pedido, registrar venda, apagar e montar o relatório."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from financas.core.errors import AppError
from financas.core.money import parse_money
from financas.revenda.registro.domain import Keep, Order, OrderItem, ResaleReport, Sale, build_report, name_key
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
    ) -> Order:
        """items: (produto, quantidade, custo por unidade) de cada modelo do pedido."""
        if not items:
            raise InvalidRecordError("Inclua pelo menos um item no pedido.")
        parsed = tuple(
            OrderItem(_text(product, "produto"), _quantity(quantity), _money(cost, "custo por unidade"))
            for product, quantity, cost in items
        )
        if len({name_key(i.product) for i in parsed}) < len(parsed):
            raise InvalidRecordError("O mesmo produto aparece duas vezes no pedido: junte as quantidades.")
        order = Order(
            0,
            self._day(day, future=True),
            _text(supplier, "fornecedor"),
            parsed,
            _money(freight or "0", "frete"),
            note.strip(),
        )
        return self.store.add_order(order)

    def add_sale(
        self,
        customer: str,
        product: str,
        quantity: int,
        unit_price: object,
        freight: object | None = None,
        day: date | None = None,
        note: str = "",
    ) -> Sale:
        sale = Sale(
            0,
            self._day(day),
            _text(customer, "cliente"),
            _text(product, "produto"),
            _quantity(quantity),
            _money(unit_price, "preço por unidade"),
            DEFAULT_SALE_FREIGHT if freight is None or freight == "" else _money(freight, "frete"),
            note.strip(),
        )
        return self.store.add_sale(sale)

    def add_keep(self, product: str, quantity: int, day: date | None = None, note: str = "") -> Keep:
        """Unidades de um pedido que ficaram para você. Data futura vale (vem junto com um pedido)."""
        keep = Keep(0, self._day(day, future=True), _text(product, "produto"), _quantity(quantity), note.strip())
        return self.store.add_keep(keep)

    def remove(self, kind: str, record_id: int) -> None:
        if not self.store.remove(kind, record_id):
            raise RecordNotFoundError("Registro não encontrado (talvez já tenha sido apagado).")
