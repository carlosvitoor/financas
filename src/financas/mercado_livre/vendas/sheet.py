"""Planilhas do Mercado Livre: vendas.xlsx e estoque.xlsx.

Estoque: Data | Produto | Quantidade | Custo | Frete | Imposto | Recebido | Lucro (fórmula) | Observação
- Cada linha é um produto de uma importação. Frete e imposto são a parte da linha no frete e no imposto
  da importação (a tela divide ao cadastrar). Recebido = quanto espera receber do ML (opcional).
  Importação = número que o sistema dá a cada importação (linhas com o mesmo número vieram juntas).
Vendas: Data | Produto | Quantidade | Custo | Recebido | Lucro (fórmula) | Observação | Recebimento
- Cada linha é uma venda. Recebido = o que caiu, já sem tarifas; Recebimento = dia em que o dinheiro
  libera (em branco = o dia da venda).
Valores são sempre o total da linha. O estoque disponível é calculado: comprado - vendido.
O tipo vem do nome da aba (Vendas/Estoque) ou do nome do arquivo.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from financas.core.money import parse_money

TEMPLATE_ROWS = 1000
MONEY = '"R$" #,##0.00'


@dataclass(frozen=True)
class Column:
    field: str
    title: str
    width: int
    number_format: str


@dataclass(frozen=True)
class SheetSpec:
    kind: str  # "vendas" | "estoque"
    sheet_name: str
    file_name: str
    columns: tuple[Column, ...]
    required: tuple[str, ...]
    help: tuple[tuple[str, str], ...]

    def col(self, name: str) -> int:
        """Número (1-based) da coluna do campo."""
        return next(i for i, c in enumerate(self.columns, start=1) if c.field == name)


_DAY = Column("day", "Data", 13, "dd/mm/yyyy")
_PRODUCT = Column("product", "Produto", 38, "@")
_QUANTITY = Column("quantity", "Quantidade", 12, "0")
_COST = Column("cost", "Custo (R$)", 14, MONEY)
_RECEIVED = Column("received", "Recebido (R$)", 15, MONEY)
_PROFIT = Column("profit", "Lucro (R$)", 14, MONEY + ';[Red]-"R$" #,##0.00')
_NOTE = Column("note", "Observação", 32, "@")
SALES = SheetSpec(
    kind="vendas",
    sheet_name="Vendas",
    file_name="vendas.xlsx",
    columns=(
        _DAY,
        _PRODUCT,
        _QUANTITY,
        _COST,
        _RECEIVED,
        _PROFIT,
        _NOTE,
        Column("release", "Recebimento", 13, "dd/mm/yyyy"),
    ),
    required=("day", "product", "cost", "received"),
    help=(
        ("Uma linha por venda.", ""),
        ("Data", "Dia da venda (ex.: 15/11/2026)."),
        ("Produto", "O mesmo nome usado no estoque, para a venda sair dele."),
        ("Quantidade", "Unidades vendidas. Em branco conta como 1."),
        ("Custo (R$)", "Quanto esses produtos custaram para você, no total da linha."),
        ("Recebido (R$)", "Quanto você recebeu de verdade, já sem tarifa e frete do Mercado Livre."),
        ("Lucro (R$)", "Calculado sozinho (Recebido - Custo)."),
        ("Observação", "Opcional."),
        ("Recebimento", "Dia em que o dinheiro libera no Mercado Pago. Em branco: o dia da venda."),
    ),
)
STOCK = SheetSpec(
    kind="estoque",
    sheet_name="Estoque",
    file_name="estoque.xlsx",
    columns=(
        _DAY,
        _PRODUCT,
        _QUANTITY,
        _COST,
        Column("freight", "Frete (R$)", 13, MONEY),
        Column("tax", "Imposto (R$)", 13, MONEY),
        _RECEIVED,
        _PROFIT,
        _NOTE,
        Column("order", "Importação", 12, "0"),
        Column("personal", "Pessoal", 10, "@"),
        Column("old", "Antigo", 10, "@"),
    ),
    required=("product", "quantity", "cost"),
    help=(
        ("Uma linha por produto de uma importação (entrada no estoque).", ""),
        ("Data", "Dia da compra (ex.: 30/10/2026). Linhas com a mesma data são a mesma importação."),
        ("Produto", "Nome do produto. Use o mesmo nome nas vendas."),
        ("Quantidade", "Unidades que entraram."),
        ("Custo (R$)", "Quanto você pagou pelo produto no total da linha (preço unitário x quantidade)."),
        (
            "Frete (R$)",
            "A parte desta linha no frete da importação, dividido por unidade. A tela divide sozinha ao cadastrar.",
        ),
        ("Imposto (R$)", "A parte desta linha no imposto da importação. A tela divide sozinha ao cadastrar."),
        ("Recebido (R$)", "Opcional: quanto espera receber do ML por esse lote, já sem tarifas (total da linha)."),
        ("Lucro (R$)", "Calculado sozinho: o lucro previsto desse lote (recebido - custo - frete - imposto)."),
        ("Importação", "Número da importação, dado pelo sistema. Linhas com o mesmo número vieram na mesma caixa."),
        ("Pessoal", "sim = item seu, não é para venda: divide frete e imposto, mas fica fora do estoque."),
        (
            "Antigo",
            "sim = estoque antigo, já pago: o custo fica só anotado e conta como zero (não é investimento; "
            "a venda dele é lucro inteiro).",
        ),
        ("Observação", "Opcional (fornecedor, lote...)."),
        ("", ""),
        ("Estoque disponível", "Calculado pelo sistema: tudo que entrou menos tudo que foi vendido."),
    ),
)
SPECS = (SALES, STOCK)

# Cabeçalho normalizado -> campo. Aceita variações para planilhas montadas à mão.
_ALIASES = (
    ("data", "day"),
    ("produto", "product"),
    ("quantidade", "quantity"),
    ("qtd", "quantity"),
    ("custo", "cost"),
    ("recebido", "received"),
    ("valor recebido", "received"),
    ("observacao", "note"),
    ("frete", "freight"),
    ("imposto", "tax"),
    ("recebimento", "release"),
    ("liberacao", "release"),
    ("importacao", "order"),
    ("pessoal", "personal"),
    ("antigo", "old"),
)
_LABELS = {
    "day": "a data",
    "product": "o produto",
    "quantity": "a quantidade",
    "cost": "o custo",
    "received": "o valor recebido",
}


@dataclass(frozen=True)
class Purchase:
    row: int
    day: date | None
    product: str
    quantity: int
    cost: Decimal  # total da linha
    received: Decimal | None = None  # quanto espera receber do ML pelo lote (opcional)
    note: str = ""
    freight: Decimal = Decimal(0)  # parte da linha no frete da importação
    tax: Decimal = Decimal(0)  # parte da linha no imposto da importação
    order: int | None = None  # número da importação (dado pelo sistema)
    personal: bool = False  # item seu: divide frete e imposto da importação, mas não entra no estoque
    old: bool = False  # estoque antigo, já pago: o custo é só anotação e conta como zero

    @property
    def full_cost(self) -> Decimal:
        """Custo da linha com frete e imposto (zero no estoque antigo: não é investimento)."""
        return Decimal(0) if self.old else self.cost + self.freight + self.tax

    @property
    def profit(self) -> Decimal | None:
        return self.received - self.full_cost if self.received is not None else None


@dataclass(frozen=True)
class Sale:
    row: int
    day: date
    product: str
    quantity: int
    cost: Decimal  # total da linha
    received: Decimal  # total da linha, já sem tarifas
    note: str = ""
    release: date | None = None  # dia em que o dinheiro libera (None = o dia da venda)

    @property
    def paid_on(self) -> date:
        return self.release or self.day

    @property
    def profit(self) -> Decimal:
        return self.received - self.cost


@dataclass
class SheetData:
    records: list = field(default_factory=list)  # Sale ou Purchase
    problems: list[str] = field(default_factory=list)

    @property
    def sales(self) -> list[Sale]:
        return [r for r in self.records if isinstance(r, Sale)]

    @property
    def purchases(self) -> list[Purchase]:
        return [r for r in self.records if isinstance(r, Purchase)]


class SheetError(ValueError):
    """Arquivo que não é uma das planilhas."""


# -- modelo -------------------------------------------------------------------------------


def build_template(spec: SheetSpec = SALES) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    book = Workbook()
    sheet = book.active
    sheet.title = spec.sheet_name
    fill = PatternFill("solid", fgColor="2F5FD8")
    for index, column in enumerate(spec.columns, start=1):
        cell = sheet.cell(row=1, column=index, value=column.title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
        cell.alignment = Alignment(vertical="center")
        sheet.column_dimensions[cell.column_letter].width = column.width
        for row in range(2, TEMPLATE_ROWS + 2):
            sheet.cell(row=row, column=index).number_format = column.number_format
    for row in range(2, TEMPLATE_ROWS + 2):
        _write_formulas(sheet, spec, row)
    sheet.row_dimensions[1].height = 22
    sheet.freeze_panes = "A2"

    last = TEMPLATE_ROWS + 1
    letter = lambda name: sheet.cell(row=1, column=spec.col(name)).column_letter  # noqa: E731
    date_rule = DataValidation(
        type="date",
        operator="greaterThan",
        formula1="DATE(2000,1,1)",
        error="Digite uma data, ex.: 15/11/2026.",
        errorTitle="Data",
        showErrorMessage=True,
    )
    qty_rule = DataValidation(
        type="whole",
        operator="greaterThan",
        formula1="0",
        error="Quantidade inteira maior que zero.",
        errorTitle="Quantidade",
        showErrorMessage=True,
    )
    money_rule = DataValidation(
        type="decimal",
        operator="greaterThanOrEqual",
        formula1="0",
        error="Valor em reais, ex.: 89,90.",
        errorTitle="Valor",
        showErrorMessage=True,
    )
    date_rule.add(f"{letter('day')}2:{letter('day')}{last}")
    qty_rule.add(f"{letter('quantity')}2:{letter('quantity')}{last}")
    money_rule.add(f"{letter('cost')}2:{letter('cost')}{last}")
    money_rule.add(f"{letter('received')}2:{letter('received')}{last}")
    for rule in (date_rule, qty_rule, money_rule):
        sheet.add_data_validation(rule)

    help_sheet = book.create_sheet("Como preencher")
    help_sheet.column_dimensions["A"].width = 20
    help_sheet.column_dimensions["B"].width = 90
    for row, (a, b) in enumerate(spec.help, start=1):
        help_sheet.cell(row=row, column=1, value=a).font = Font(bold=True)
        help_sheet.cell(row=row, column=2, value=b)

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _write_formulas(sheet, spec: SheetSpec, row: int) -> None:
    from openpyxl.styles import Font

    letter = lambda f: sheet.cell(row=1, column=spec.col(f)).column_letter  # noqa: E731
    cost, received = letter("cost"), letter("received")
    extras = "".join(f"-N({letter(f)}{row})" for f in ("freight", "tax") if any(c.field == f for c in spec.columns))
    formula = f'=IF(OR({cost}{row}="",{received}{row}=""),"",{received}{row}-{cost}{row}{extras})'
    sheet.cell(row=row, column=spec.col("profit"), value=formula).font = Font(color="1D8A4F")


# -- leitura ------------------------------------------------------------------------------


def _norm(text: object) -> str:
    plain = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"\(.*?\)", "", plain)
    return re.sub(r"[^a-z ]", "", plain).strip()


def _field(header: object) -> str | None:
    name = _norm(header)
    return next((f for key, f in _ALIASES if name == key or name.startswith(key + " ")), None) if name else None


def _date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    match = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", str(value).strip())
    if not match:
        raise ValueError(f"data {value!r} inválida (use dd/mm/aaaa)")
    day, month, year = (int(x) for x in match.groups())
    return date(year + 2000 if year < 100 else year, month, day)


def _open(content: bytes | Path):
    from openpyxl import load_workbook

    try:
        source = io.BytesIO(content) if isinstance(content, (bytes, bytearray)) else content
        return load_workbook(source, data_only=True, read_only=True)
    except PermissionError:
        raise
    except Exception as error:  # zip inválido, outro formato com extensão .xlsx etc.
        raise SheetError("Não consegui abrir o arquivo. Envie um .xlsx (Excel).") from error


def _kind_hint(text: str) -> SheetSpec | None:
    name = _norm(text)
    if "estoque" in name:
        return STOCK
    if "venda" in name:
        return SALES
    return None


def detect(content: bytes | Path, file_name: str = "") -> tuple[SheetSpec, SheetData]:
    """Descobre se é a planilha de vendas ou de estoque (nome da aba ou do arquivo) e já lê.

    As colunas obrigatórias são as mesmas nas duas, então elas só servem para achar o cabeçalho.
    """
    book = _open(content)
    try:
        for sheet in book.worksheets:
            hint = (
                _kind_hint(sheet.title)
                or _kind_hint(file_name)
                or _kind_hint(str(content) if isinstance(content, Path) else "")
            )
            rows = list(sheet.iter_rows(values_only=True))
            for index, row in enumerate(rows[:20]):
                columns = {_field(v): i for i, v in enumerate(row) if _field(v)}
                if not all(f in columns for f in STOCK.required):
                    continue
                if hint is None:
                    raise SheetError(
                        'Não sei se esta planilha é de vendas ou de estoque. Chame a aba de "Vendas" ou '
                        '"Estoque", ou use o botão de envio da planilha certa.'
                    )
                return hint, _read_rows(hint, rows[index + 1 :], columns, first_row=index + 2)
    finally:
        book.close()
    raise SheetError(
        "Não reconheci a planilha. Ela precisa das colunas Data, Produto, Quantidade, Custo e Recebido. "
        "Use os modelos da aba Mercado Livre."
    )


def read_sheet(content: bytes | Path, spec: SheetSpec = SALES) -> SheetData:
    """Lê a planilha sabendo de antemão o tipo (o nome da aba não precisa bater)."""
    book = _open(content)
    try:
        for sheet in book.worksheets:
            rows = list(sheet.iter_rows(values_only=True))
            for index, row in enumerate(rows[:20]):
                columns = {_field(v): i for i, v in enumerate(row) if _field(v)}
                if all(f in columns for f in spec.required):
                    return _read_rows(spec, rows[index + 1 :], columns, first_row=index + 2)
    finally:
        book.close()
    needed = ", ".join(_LABELS[f].split(" ", 1)[1] for f in spec.required)
    raise SheetError(
        f"Não encontrei as colunas da planilha de {spec.kind} ({needed}). Use o modelo da aba Mercado Livre."
    )


def _read_rows(spec: SheetSpec, rows: list[tuple], columns: dict[str, int], first_row: int) -> SheetData:
    data = SheetData()
    get = lambda row, f: row[columns[f]] if f in columns and columns[f] < len(row) else None  # noqa: E731
    for number, row in enumerate(rows, start=first_row):
        values = {
            f: get(row, f)
            for f in (
                "day",
                "product",
                "quantity",
                "cost",
                "received",
                "note",
                "freight",
                "tax",
                "release",
                "order",
                "personal",
                "old",
            )
        }
        if all(v in (None, "") for k, v in values.items() if k not in ("quantity", "personal", "old")):
            continue  # linha vazia (inclui as do modelo, que só têm fórmula)
        missing = [_LABELS[f] for f in spec.required if values[f] in (None, "")]
        if missing:
            data.problems.append(
                f"{spec.file_name}, linha {number}: falta {' e '.join(missing)}. A linha foi ignorada."
            )
            continue
        try:
            quantity = int(Decimal(str(values["quantity"]))) if values["quantity"] not in (None, "") else 1
            if quantity <= 0:
                raise ValueError("quantidade deve ser maior que zero")
            common = {
                "row": number,
                "product": str(values["product"]).strip(),
                "quantity": quantity,
                "cost": parse_money(values["cost"]),
                "note": str(values["note"] or "").strip(),
            }
            if spec is SALES:
                record = Sale(
                    day=_date(values["day"]),
                    received=parse_money(values["received"]),
                    release=_date(values["release"]) if values["release"] not in (None, "") else None,
                    **common,
                )
                negative = record.cost < 0 or record.received < 0
            else:
                money = lambda f, v=values: parse_money(v[f]) if v[f] not in (None, "") else None  # noqa: E731
                record = Purchase(
                    day=_date(values["day"]) if values["day"] not in (None, "") else None,
                    received=money("received"),
                    freight=money("freight") or Decimal(0),
                    tax=money("tax") or Decimal(0),
                    order=int(Decimal(str(values["order"]))) if values["order"] not in (None, "") else None,
                    personal=_norm(values["personal"]) in ("sim", "s", "x", "pessoal", "true", "1"),
                    old=_norm(values["old"]) in ("sim", "s", "x", "antigo", "true", "1"),
                    **common,
                )
                negative = min(record.cost, record.freight, record.tax) < 0 or (
                    record.received is not None and record.received < 0
                )
        except (ValueError, ArithmeticError) as error:
            data.problems.append(f"{spec.file_name}, linha {number}: {error}. A linha foi ignorada.")
            continue
        if negative:
            data.problems.append(
                f"{spec.file_name}, linha {number}: valores não podem ser negativos. A linha foi ignorada."
            )
            continue
        data.records.append(record)
    return data


# -- escrita ------------------------------------------------------------------------------


def append_record(path: Path, spec: SheetSpec, record: Sale | Purchase) -> int:
    return append_records(path, spec, [record])[0]


def append_records(path: Path, spec: SheetSpec, records: list[Sale] | list[Purchase]) -> list[int]:
    """Grava as linhas a partir da primeira vazia da planilha (mantém formatação e fórmulas), num só salvamento.

    Acha as colunas pelo cabeçalho; numa planilha antiga, as colunas novas (Frete, Imposto, Recebimento)
    entram no fim. Devolve os números das linhas. Levanta PermissionError se o Excel estiver com o arquivo aberto.
    """
    from openpyxl import load_workbook

    book = load_workbook(path)
    sheet = book[spec.sheet_name] if spec.sheet_name in book.sheetnames else book.worksheets[0]
    header = {_field(c.value): c.column for c in sheet[1] if _field(c.value)}
    for column in spec.columns:
        if column.field != "profit" and column.field not in header:
            index = sheet.max_column + 1
            cell = sheet.cell(row=1, column=index, value=column.title)
            sheet.column_dimensions[cell.column_letter].width = column.width
            header[column.field] = index
    formats = {c.field: c.number_format for c in spec.columns}
    row = 2
    while sheet.cell(row=row, column=header["product"]).value not in (None, ""):
        row += 1
    rows = []
    for record in records:
        for name, value in _values(record).items():
            sheet.cell(row=row, column=header[name], value=value).number_format = formats[name]
        if row > TEMPLATE_ROWS + 1:
            _write_formulas(sheet, spec, row)
        rows.append(row)
        row += 1
    temp = path.with_name(f"~$gravando-{path.name}")
    book.save(temp)
    temp.replace(path)
    return rows


def update_cells(path: Path, spec: SheetSpec, changes: dict[int, dict[str, object]]) -> None:
    """Troca valores de linhas que já existem ({linha: {campo: valor}}), achando as colunas pelo cabeçalho.

    Numa planilha antiga, a coluna que faltar (ex.: Imposto) entra no fim. PermissionError se estiver aberta.
    """
    from openpyxl import load_workbook

    book = load_workbook(path)
    sheet = book[spec.sheet_name] if spec.sheet_name in book.sheetnames else book.worksheets[0]
    header = {_field(c.value): c.column for c in sheet[1] if _field(c.value)}
    formats = {c.field: c.number_format for c in spec.columns}
    for fields in changes.values():
        for name in fields:
            if name not in header:
                column = next(c for c in spec.columns if c.field == name)
                index = sheet.max_column + 1
                cell = sheet.cell(row=1, column=index, value=column.title)
                sheet.column_dimensions[cell.column_letter].width = column.width
                header[name] = index
    for row, fields in changes.items():
        for name, value in fields.items():
            sheet.cell(row=row, column=header[name], value=value).number_format = formats[name]
    temp = path.with_name(f"~$gravando-{path.name}")
    book.save(temp)
    temp.replace(path)


def _values(record: Sale | Purchase) -> dict:
    money = lambda v: float(v) if v is not None else None  # noqa: E731
    values = {
        "day": record.day,
        "product": record.product,
        "quantity": record.quantity,
        "cost": float(record.cost),
        "received": money(record.received),
        "note": record.note or None,
    }
    if isinstance(record, Sale):
        values["release"] = record.release
    else:
        values["freight"] = money(record.freight) if record.freight else None
        values["tax"] = money(record.tax) if record.tax else None
        values["order"] = record.order
        values["personal"] = "sim" if record.personal else None
        values["old"] = "sim" if record.old else None
    return values
