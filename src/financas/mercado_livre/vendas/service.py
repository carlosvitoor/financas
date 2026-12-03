"""Caso de uso: vendas.xlsx + estoque.xlsx viram o painel e o estoque do Mercado Livre."""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from financas.core.errors import InvalidFileError
from financas.core.money import parse_money
from financas.mercado_livre.vendas.domain import StockError, check_sale, product_key, stock
from financas.mercado_livre.vendas.sheet import (
    SALES,
    SPECS,
    STOCK,
    Purchase,
    Sale,
    SheetData,
    SheetError,
    SheetSpec,
    append_record,
    build_template,
    detect,
    read_sheet,
)

_LOCK = threading.Lock()  # uma gravação por vez nas planilhas


class InvalidSaleError(InvalidFileError):
    code = "invalid_input"


@dataclass(frozen=True)
class FileState:
    spec: SheetSpec
    path: Path
    exists: bool
    modified: datetime | None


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

    # -- gravação pela tela -----------------------------------------------------------------

    def add_sale(self, product: str, quantity: int, received: str, day: date | None = None, note: str = "") -> Sale:
        """Registra a venda de um produto do estoque. O custo vem do custo médio de compra."""
        day = day or self._today
        with _LOCK:
            current = self.state()
            try:
                item = check_sale(stock(current.purchases, current.history), product, quantity)
            except StockError as error:
                raise InvalidSaleError(str(error)) from None
            if day > self._today:
                raise InvalidSaleError("A data da venda não pode ser no futuro.")
            value = self._money(received, "recebido")
            cost = ((item.unit_cost or Decimal(0)) * quantity).quantize(Decimal("0.01"))
            sale = Sale(0, day, item.name, quantity, cost, value, note.strip())
            self._append(SALES, sale)
            return sale

    def add_purchase(
        self,
        product: str,
        quantity: int,
        unit_cost: str,
        unit_expected: str | None = None,
        day: date | None = None,
        note: str = "",
    ) -> Purchase:
        """Entrada no estoque: custo e recebido previstos são unitários na tela, totais na planilha."""
        name = " ".join(product.split())
        if not name:
            raise InvalidSaleError("Informe o produto.")
        if quantity <= 0:
            raise InvalidSaleError("A quantidade deve ser maior que zero.")
        cost = self._money(unit_cost, "custo") * quantity
        expected = (
            self._money(unit_expected, "recebido previsto") * quantity if unit_expected not in (None, "") else None
        )
        with _LOCK:
            current = self.state()
            known = {i.key: i.name for i in stock(current.purchases, current.history)}
            name = known.get(product_key(name), name)  # usa a grafia que já existe no estoque
            purchase = Purchase(0, day or self._today, name, quantity, cost, expected, note.strip())
            self._append(STOCK, purchase)
            return purchase

    def _append(self, spec: SheetSpec, record) -> None:
        path = self.ensure_sheet(spec)
        try:
            append_record(path, spec, record)
        except PermissionError:
            raise InvalidSaleError(
                f"A planilha {spec.file_name} está aberta no Excel. Feche o arquivo e tente de novo."
            ) from None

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
        """Valida e troca a planilha; a anterior fica como <nome>.anterior.xlsx."""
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
                if path.exists():
                    os.replace(path, path.with_name(path.stem + ".anterior.xlsx"))
                os.replace(temp, path)
            except PermissionError:
                temp.unlink(missing_ok=True)
                raise InvalidFileError(
                    f"A planilha {spec.file_name} está aberta no Excel. Feche o arquivo e envie de novo."
                ) from None
        return spec, data
