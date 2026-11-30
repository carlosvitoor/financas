import io
from datetime import date
from decimal import Decimal as D

import pytest
from openpyxl import Workbook, load_workbook

from financas.modules.mercado_livre.domain import StockError, check_sale, stock
from financas.modules.mercado_livre.service import MercadoLivreService
from financas.modules.mercado_livre.sheet import (
    SALES,
    STOCK,
    Purchase,
    Sale,
    SheetError,
    build_template,
    detect,
    read_sheet,
)

TODAY = date(2026, 11, 27)


def test_both_sheets_have_the_same_columns_and_profit_formula():
    sales = load_workbook(io.BytesIO(build_template(SALES)))["Vendas"]
    stock_sheet = load_workbook(io.BytesIO(build_template(STOCK)))["Estoque"]
    headers = lambda s: [c.value for c in s[1]]  # noqa: E731
    assert (
        headers(sales)
        == headers(stock_sheet)
        == ["Data", "Produto", "Quantidade", "Custo (R$)", "Recebido (R$)", "Lucro (R$)", "Observação"]
    )
    assert stock_sheet["F2"].value.startswith("=IF(")


def test_kind_comes_from_sheet_or_file_name():
    assert detect(build_template(STOCK))[0] is STOCK
    assert detect(build_template(SALES))[0] is SALES
    book = Workbook()
    book.active.title = "Planilha1"
    book.active.append(["Data", "Produto", "Quantidade", "Custo", "Recebido"])
    out = io.BytesIO()
    book.save(out)
    assert detect(out.getvalue(), "meu estoque.xlsx")[0] is STOCK
    with pytest.raises(SheetError):
        detect(out.getvalue(), "planilha.xlsx")


def test_stock_is_purchases_minus_sales_with_average_cost_and_expected_profit():
    purchases = [
        Purchase(2, date(2026, 10, 1), "Fone", 10, D("300"), D("700")),
        Purchase(3, date(2026, 11, 1), "fone", 10, D("340"), None),  # sem recebido previsto
        Purchase(4, date(2026, 11, 2), "Capa", 5, D("40"), D("125")),
    ]
    sales = [
        Sale(2, date(2026, 11, 10), "FONE", 4, D("128"), D("280")),
        Sale(3, date(2026, 11, 11), "Capa", 5, D("40"), D("120")),
    ]
    items = {i.name: i for i in stock(purchases, sales)}
    fone, capa = items["Fone"], items["Capa"]
    assert (fone.bought, fone.sold, fone.available) == (20, 4, 16)
    assert fone.unit_cost == D("32.00")
    assert fone.unit_expected == D("70.00")
    assert fone.stock_value == D("512.00")
    assert fone.expected_profit == D("608.00")
    assert capa.available == 0
    assert list(items)[-1] == "Capa"
    assert check_sale(list(items.values()), "fone", 16).name == "Fone"
    with pytest.raises(StockError, match="Só há 16"):
        check_sale(list(items.values()), "Fone", 17)
    with pytest.raises(StockError, match="não está no estoque"):
        check_sale(list(items.values()), "Mouse", 1)


def test_register_purchase_and_sale_write_the_sheets(tmp_path):
    service = MercadoLivreService(tmp_path, TODAY)
    p = service.add_purchase("Fone  Bluetooth", 10, "32,00", "69,90")
    assert (p.cost, p.received) == (D("320.00"), D("699.00"))
    service.add_purchase("fone bluetooth", 5, "35", None)  # mesma grafia do estoque
    sale = service.add_sale("FONE BLUETOOTH", 2, "139,80", note="cliente SP")
    assert sale.product == "Fone  Bluetooth" or sale.product == "Fone Bluetooth"
    assert sale.cost == D("66.00")  # custo médio 33,00 x 2
    state = service.state()
    assert len(state.purchases) == 2
    assert state.purchases[1].product == state.purchases[0].product
    assert [(s.quantity, s.received, s.note) for s in state.sales] == [(2, D("139.80"), "cliente SP")]
    item = stock(state.purchases, state.sales)[0]
    assert item.available == 13
    # a fórmula de lucro do modelo continua na linha gravada
    sheet = load_workbook(tmp_path / "vendas.xlsx")["Vendas"]
    assert sheet["B2"].value
    assert sheet["F2"].value.startswith("=IF(")
    assert read_sheet(tmp_path / "estoque.xlsx", STOCK).purchases[0].received == D("699.00")


def test_api_sale_flow(tmp_path):
    from test_api import make_client

    client = make_client(tmp_path)
    no_stock = client.post("/api/mercado-livre/vendas", json={"produto": "Fone", "quantidade": 1, "recebido": "70"})
    assert no_stock.status_code == 422
    assert "não está no estoque" in no_stock.json()["error"]["message"]

    saved = client.post(
        "/api/mercado-livre/estoque",
        json={"produto": "Fone", "quantidade": 3, "custo_unitario": "32", "recebido_unitario": "69,90"},
    )
    assert saved.status_code == 200
    assert "Entrada registrada" in saved.json()["message"]
    sold = client.post(
        "/api/mercado-livre/vendas",
        json={"produto": "fone", "quantidade": 2, "recebido": "139,80", "data": "2026-11-20"},
    )
    assert sold.status_code == 200
    assert "Saiu do estoque" in sold.json()["message"]
    too_many = client.post("/api/mercado-livre/vendas", json={"produto": "Fone", "quantidade": 2, "recebido": "70"})
    assert too_many.status_code == 422
    assert "Só há 1" in too_many.json()["error"]["message"]

    body = client.get("/api/mercado-livre/resumo?ano=todos").json()
    assert body["stock"][0]["available"] == 1
    assert body["stock_totals"]["units"] == 1
    assert body["totals"]["sales"] == 1
    assert body["totals"]["profit"] == 75.8
