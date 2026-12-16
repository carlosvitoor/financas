"""Caso de uso: vendas.xlsx + estoque.xlsx viram o painel e o estoque do Mercado Livre."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from financas.core.documents import put_in_place
from financas.core.errors import InvalidFileError
from financas.core.money import parse_money
from financas.mercado_livre.vendas.domain import StockError, check_sale, imports, product_key, split, stock
from financas.mercado_livre.vendas.sheet import (
    SALES,
    SPECS,
    STOCK,
    Purchase,
    Sale,
    SheetData,
    SheetError,
    SheetSpec,
    append_records,
    build_template,
    detect,
    read_sheet,
    update_cells,
)

MAX_RELEASE_DAYS = 120  # o Mercado Pago libera em semanas; mais que isso é ano digitado errado
_LOCK = threading.Lock()  # uma gravação por vez nas planilhas


class InvalidSaleError(InvalidFileError):
    code = "invalid_input"


@dataclass(frozen=True)
class FileState:
    spec: SheetSpec
    path: Path
    exists: bool
    modified: datetime | None


@dataclass(frozen=True)
class Release:
    day: date  # dia em que o dinheiro libera no Mercado Pago
    label: str  # "1x Produto"
    amount: Decimal  # recebido, já sem tarifas
    sold_on: date


@dataclass
class State:
    files: list[FileState]
    sales: list[Sale]
    purchases: list[Purchase]
    problems: list[str] = field(default_factory=list)
    history: list[Sale] = field(default_factory=list)  # todas as vendas (o estoque conta desde a primeira compra)


def spec_for(kind: str) -> SheetSpec:
    spec = next((s for s in SPECS if s.kind == kind), None)
    if spec is None:
        raise InvalidFileError(f"Planilha desconhecida: {kind!r}. Use vendas ou estoque.")
    return spec


class MercadoLivreService:
    def __init__(self, folder: Path, today: date, since: date | None = None) -> None:
        self._folder = folder
        self._today = today
        self._since = since  # vendas de antes disso não contam (o estoque ainda conta)

    @property
    def today(self) -> date:
        return self._today

    def path(self, spec: SheetSpec) -> Path:
        return self._folder / spec.file_name

    def ensure_sheet(self, spec: SheetSpec = SALES) -> Path:
        """Cria a planilha vazia (a partir do modelo) se ainda não existir."""
        path = self.path(spec)
        if not path.exists():
            self._folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(build_template(spec))
        return path

    # -- leitura ----------------------------------------------------------------------------

    def _read(self, spec: SheetSpec) -> tuple[FileState, SheetData]:
        path = self.path(spec)
        if not path.exists():
            return FileState(spec, path, False, None), SheetData()
        try:
            data = read_sheet(path, spec)
        except SheetError as error:
            data = SheetData(problems=[f"{spec.file_name}: {error}"])
        except PermissionError:
            data = SheetData(problems=[f"{spec.file_name} está bloqueada pelo Excel. Salve e tente de novo."])
        return FileState(spec, path, True, datetime.fromtimestamp(path.stat().st_mtime)), data

    def state(self) -> State:
        sales_file, sales = self._read(SALES)
        stock_file, purchases = self._read(STOCK)
        kept = [s for s in sales.sales if not self._since or s.day >= self._since]
        problems = sales.problems + purchases.problems
        return State([sales_file, stock_file], kept, purchases.purchases, problems, sales.sales)

    def releases(self) -> list[Release]:
        """Dinheiro de cada venda no dia em que libera no Mercado Pago (o que as outras telas usam)."""
        return [
            Release(s.paid_on, f"{s.quantity}x {s.product}", s.received, s.day)
            for s in self.state().sales
            if s.received > 0
        ]

    # -- gravação pela tela -----------------------------------------------------------------

    def add_sale(
        self,
        product: str,
        quantity: int,
        received: str,
        day: date | None = None,
        note: str = "",
        release: date | None = None,
    ) -> Sale:
        """Registra a venda de um produto do estoque. O custo é o que as unidades custaram de verdade na importação
        delas (com frete e imposto), da mais antiga para a mais nova.

        release: dia em que o dinheiro libera no Mercado Pago (pode ser depois de hoje).
        """
        day = day or self._today
        with _LOCK:
            current = self.state()
            try:
                item = check_sale(stock(current.purchases, current.history), product, quantity)
            except StockError as error:
                raise InvalidSaleError(str(error)) from None
            if day > self._today:
                raise InvalidSaleError("A data da venda não pode ser no futuro.")
            if release:
                self._check_release(day, release)
            value = self._money(received, "recebido")
            cost = item.cost_of(quantity)
            sale = Sale(0, day, item.name, quantity, cost, value, note.strip(), release if release != day else None)
            self._append(SALES, sale)
            return sale

    def change_release(self, row: int, product: str, release: date) -> Sale:
        """Muda o dia em que o dinheiro de uma venda libera (o Mercado Pago costuma antecipar na entrega).

        product: confere se a linha ainda é a mesma venda (a planilha pode ter mudado com a tela aberta).
        """
        with _LOCK:
            sale = next((s for s in self.state().sales if s.row == row), None)
            if sale is None or product_key(sale.product) != product_key(product):
                raise InvalidSaleError("Não achei essa venda: a planilha mudou. Atualize a tela e tente de novo.")
            self._check_release(sale.day, release)
            self._update(SALES, {row: {"release": release}})
            return replace(sale, release=release)

    def add_import(
        self, items: list[dict], freight: str | None = None, tax: str | None = None,
        day: date | None = None, note: str = "",
    ) -> list[Purchase]:  # fmt: skip
        """Importação: os produtos entram no estoque, cada um com a sua parte do frete e do imposto.

        Frete: por unidade (é cobrado por peso/volume, não por valor). Imposto: proporcional ao valor pago,
        como a Receita cobra (se todos custaram R$ 0, dividido igual por linha).

        items: [{produto, quantidade, custo_unitario, recebido_unitario?}], valores unitários.
        """
        if not items:
            raise InvalidSaleError("Inclua pelo menos um produto na importação.")
        day = day or self._today
        if day > self._today:
            raise InvalidSaleError("A data da compra não pode ser no futuro.")
        freight_total = self._money(freight, "frete") if freight not in (None, "") else Decimal(0)
        tax_total = self._money(tax, "imposto") if tax not in (None, "") else Decimal(0)
        lines = []
        for n, item in enumerate(items, start=1):
            name = " ".join(str(item.get("produto") or "").split())
            quantity = int(item.get("quantidade") or 0)
            if not name:
                raise InvalidSaleError(f"Produto {n}: informe o nome.")
            if quantity <= 0:
                raise InvalidSaleError(f"{name}: a quantidade deve ser maior que zero.")
            cost = self._money(item.get("custo_unitario") or "0", f"custo de {name}") * quantity
            expected = item.get("recebido_unitario")
            received = self._money(expected, "recebido previsto") * quantity if expected not in (None, "") else None
            lines.append((name, quantity, cost, received, bool(item.get("pessoal"))))
        if all(personal for *_, personal in lines):
            raise InvalidSaleError("A importação precisa de pelo menos um produto para venda.")
        freights = split(freight_total, [Decimal(line[1]) for line in lines])  # por unidade
        taxes = split(tax_total, [line[2] for line in lines])  # pelo valor
        with _LOCK:
            current = self.state()
            number = self._number_old_imports(current.purchases)
            known = {i.key: i.name for i in stock(current.purchases, current.history)}
            purchases = [
                Purchase(
                    0,
                    day,
                    name if personal else known.get(product_key(name), name),
                    quantity,
                    cost,
                    None if personal else received,
                    note.strip(),
                    f,
                    t,
                    number,
                    personal,
                )
                for (name, quantity, cost, received, personal), f, t in zip(lines, freights, taxes, strict=True)
            ]
            self._append_many(STOCK, purchases)
            return purchases

    def add_old_stock(self, items: list[tuple[str, int, str]]) -> list[Purchase]:
        """Estoque antigo, já pago: (produto, quantidade, custo unitário). Entra no estoque com custo zero;
        o custo fica só anotado. Sem data e sem importação."""
        lines = []
        for raw, quantity, unit in items:
            name = " ".join(str(raw).split())
            if not name or quantity <= 0:
                raise InvalidSaleError(f"Estoque antigo: confira o produto {name!r} e a quantidade.")
            lines.append((name, quantity, self._money(unit, f"custo de {name}") * quantity))
        with _LOCK:
            current = self.state()
            known = {i.key: i.name for i in stock(current.purchases, current.history)}
            purchases = [
                Purchase(0, None, known.get(product_key(name), name), quantity, cost, old=True)
                for name, quantity, cost in lines
            ]
            self._append_many(STOCK, purchases)
            return purchases

    def _number_old_imports(self, purchases: list[Purchase]) -> int:
        """Dá número às importações antigas (sem número: agrupadas pelo dia) e devolve o próximo número."""
        last = max((p.order for p in purchases if p.order is not None), default=0)
        changes: dict[int, dict[str, object]] = {}
        for imp in sorted((i for i in imports(purchases) if i.id is None), key=lambda i: i.day or date.min):
            last += 1
            changes.update({p.row: {"order": last} for p in imp.items})
        if changes:
            self._update(STOCK, changes)
        return last + 1

    def _update(self, spec: SheetSpec, changes: dict[int, dict[str, object]]) -> None:
        try:
            update_cells(self.path(spec), spec, changes)
        except PermissionError:
            raise InvalidSaleError(
                f"A planilha {spec.file_name} está aberta no Excel. Feche o arquivo e tente de novo."
            ) from None

    def add_tax(self, number: int, value: str) -> tuple[list[Purchase], Decimal]:
        """Imposto que chegou depois da compra: soma ao imposto da importação (pelo número), dividido entre
        os produtos dela pela mesma regra da importação (proporcional ao valor pago; tudo zero = igual)."""
        amount = self._money(value, "imposto")
        if not amount:
            raise InvalidSaleError("Informe quanto pagou de imposto (ex.: 146,51).")
        with _LOCK:
            items = [p for p in self.state().purchases if p.order == number]
            if not items:
                raise InvalidSaleError(f"Não há a importação #{number}.")
            parts = split(amount, [p.cost for p in items])
            self._update(STOCK, {p.row: {"tax": float(p.tax + part)} for p, part in zip(items, parts, strict=True)})
            return items, amount

    def _append(self, spec: SheetSpec, record) -> None:
        self._append_many(spec, [record])

    def _append_many(self, spec: SheetSpec, records: list) -> None:
        path = self.ensure_sheet(spec)
        try:
            append_records(path, spec, records)
        except PermissionError:
            raise InvalidSaleError(
                f"A planilha {spec.file_name} está aberta no Excel. Feche o arquivo e tente de novo."
            ) from None

    @staticmethod
    def _check_release(sold_on: date, release: date) -> None:
        if release < sold_on:
            raise InvalidSaleError("O dinheiro não pode liberar antes da venda.")
        if (release - sold_on).days > MAX_RELEASE_DAYS:
            raise InvalidSaleError(
                f"{release:%d/%m/%Y} fica a mais de {MAX_RELEASE_DAYS} dias da venda ({sold_on:%d/%m/%Y}). Confira o ano."
            )

    @staticmethod
    def _money(text: str | None, label: str) -> Decimal:
        try:
            value = parse_money(text if text is not None else "")
        except ValueError:
            raise InvalidSaleError(f"Valor de {label} inválido. Use, por exemplo, 89,90.") from None
        if value < 0:
            raise InvalidSaleError(f"O {label} não pode ser negativo.")
        return value

    # -- envio de planilha ------------------------------------------------------------------

    def replace(self, content: bytes, kind: str | None = None, file_name: str = "") -> tuple[SheetSpec, SheetData]:
        """Valida e troca a planilha (fica só a mais nova)."""
        try:
            if kind:
                spec = spec_for(kind)
                data = read_sheet(content, spec)
            else:
                spec, data = detect(content, file_name)
        except SheetError as error:
            raise InvalidFileError(str(error)) from None
        path = self.path(spec)
        self._folder.mkdir(parents=True, exist_ok=True)
        temp = self._folder / f"~$envio-{spec.file_name}"
        with _LOCK:
            temp.write_bytes(content)
            try:
                put_in_place(temp, path)
            except PermissionError:
                temp.unlink(missing_ok=True)
                raise InvalidFileError(
                    f"A planilha {spec.file_name} está aberta no Excel. Feche o arquivo e envie de novo."
                ) from None
        return spec, data
