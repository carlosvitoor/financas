import io
from datetime import date, datetime
from decimal import Decimal as D

import pytest
from openpyxl import Workbook, load_workbook

from financas.mercado_livre.vendas.domain import by_month, by_product, totals
from financas.mercado_livre.vendas.sheet import SheetError, build_template, read_sheet


def filled(rows, headers=("Data", "Produto", "Quantidade", "Custo (R$)", "Recebido (R$)", "Lucro (R$)", "Observação")):
    """Planilha a partir do modelo, como se fosse preenchida no Excel."""
    book = load_workbook(io.BytesIO(build_template()))
    sheet = book["Vendas"]
    for col, title in enumerate(headers, start=1):
        sheet.cell(row=1, column=col, value=title)
    for r, values in enumerate(rows, start=2):
        for c, value in enumerate(values, start=1):
            if c != 6:  # coluna de lucro fica com a fórmula do modelo
                sheet.cell(row=r, column=c, value=value)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_empty_template_reads_as_no_sales():
    data = read_sheet(build_template())
    assert data.sales == []
    assert data.problems == []


def test_template_has_profit_formula_and_help_sheet():
    book = load_workbook(io.BytesIO(build_template()))
    assert book["Vendas"]["F2"].value.startswith("=IF(")
    assert "Como preencher" in book.sheetnames


def test_reads_numbers_texts_and_dates_in_any_common_format():
    data = read_sheet(
        filled(
            [
                (datetime(2026, 11, 15), "Fone Bluetooth", 2, 70, 151.30, None, "promo"),
                ("18/11/2026", "Capa iPhone 13", None, "8,50", "R$ 27,46"),
                ("20/11/26", "fone  bluetooth", 1, "35", "75,65"),
            ]
        )
    )
    assert data.problems == []
    first, second, third = data.sales
    assert (first.day, first.quantity, first.cost, first.received, first.note) == (
        date(2026, 11, 15),
        2,
        D("70.00"),
        D("151.30"),
        "promo",
    )
    assert (second.day, second.quantity, second.profit) == (date(2026, 11, 18), 1, D("18.96"))
    assert third.day == date(2026, 11, 20)


def test_bad_lines_become_problems_and_are_skipped():
    data = read_sheet(
        filled(
            [
                (date(2026, 11, 1), "Ok", 1, 10, 20),
                (date(2026, 11, 2), "Sem recebido", 1, 10, None),
                ("ontem", "Data ruim", 1, 10, 20),
                (date(2026, 11, 3), "Valor ruim", 1, "dez", 20),
                (date(2026, 11, 4), "Qtd zero", 0, 10, 20),
            ]
        )
    )
    assert [s.product for s in data.sales] == ["Ok"]
    assert len(data.problems) == 4
    assert data.problems[0].startswith("vendas.xlsx, linha 3: falta o valor recebido")


def test_accepts_own_sheet_with_header_variations():
    book = Workbook()
    sheet = book.active
    sheet.append(["Minhas vendas"])
    sheet.append(["data", "PRODUTO", "Qtd", "custo", "Valor recebido"])
    sheet.append(["01/10/2026", "Mouse", 3, "60,00", "105,00"])
    out = io.BytesIO()
    book.save(out)
    data = read_sheet(out.getvalue())
    assert data.sales[0].quantity == 3
    assert data.sales[0].profit == D("45.00")


def test_rejects_files_that_are_not_the_sheet():
    with pytest.raises(SheetError):
        read_sheet(b"nao e excel")
    book = Workbook()
    book.active.append(["outra", "coisa"])
    out = io.BytesIO()
    book.save(out)
    with pytest.raises(SheetError):
        read_sheet(out.getvalue())


def test_totals_products_and_months():
    sales = read_sheet(
        filled(
            [
                (date(2026, 10, 5), "Fone Bluetooth", 1, 35, 75.65),
                (date(2026, 11, 15), "Fone Bluetooth", 2, 70, 151.30),
                (date(2026, 11, 18), "Capa", 1, 30, 25),
                (date(2026, 11, 20), "fóne bluetooth ", 1, 35, 75.65),
            ]
        )
    ).sales
    t = totals(sales)
    assert (t.sales, t.units, t.profit) == (4, 5, D("157.60"))
    assert t.margin.quantize(D("0.001")) == D("0.481")  # 157,60 / 327,60
    products = by_product(sales)
    assert [p.name for p in products] == ["Fone Bluetooth", "Capa"]  # grafias diferentes juntas
    assert products[0].totals.units == 4
    assert products[1].totals.profit == D("-5")
    months = by_month(sales, 2026)
    assert len(months) == 12
    assert months[10].totals.sales == 3
    assert [m.month for m in by_month(sales, None)] == ["2026-10", "2026-11"]


def test_endpoints(tmp_path):
    from conftest import make_client

    client = make_client(tmp_path)
    empty = client.get("/api/mercado-livre/resumo").json()
    assert [f["exists"] for f in empty["files"]] == [False, False]
    assert empty["totals"]["sales"] == 0

    download = client.get("/api/mercado-livre/planilha")
    assert download.status_code == 200
    assert (tmp_path / "mercado-livre" / "vendas.xlsx").exists()

    content = filled(
        [
            (date(2025, 12, 10), "Fone", 1, 35, 75),
            (date(2026, 11, 15), "Fone", 2, 70, 150),
            (date(2026, 11, 16), "X", 1, 10, None),
        ]
    )
    upload = client.post("/api/mercado-livre/planilha", content=content)  # tipo pela aba "Vendas"
    assert upload.json() == {
        "kind": "vendas",
        "records": 2,
        "problems": ["vendas.xlsx, linha 4: falta o valor recebido. A linha foi ignorada."],
    }
    assert sorted(p.name for p in (tmp_path / "mercado-livre").iterdir() if p.suffix == ".xlsx") == ["vendas.xlsx"]

    body = client.get("/api/mercado-livre/resumo?ano=2025").json()
    assert body["year"] == 2025
    assert body["totals"]["profit"] == 40.0
    every = client.get("/api/mercado-livre/resumo?ano=todos").json()
    assert every["year"] is None
    assert every["totals"]["sales"] == 2
    assert len(every["months"]) == 12

    bad = client.post("/api/mercado-livre/planilha", content=b"lixo")
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_file"
