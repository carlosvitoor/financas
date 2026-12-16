import io
from datetime import date
from decimal import Decimal as D

import pytest
from openpyxl import Workbook, load_workbook

from financas.mercado_livre.vendas.domain import StockError, check_sale, stock
from financas.mercado_livre.vendas.service import InvalidSaleError, MercadoLivreService
from financas.mercado_livre.vendas.sheet import (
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


def test_sheets_columns_and_profit_formula():
    sales = load_workbook(io.BytesIO(build_template(SALES)))["Vendas"]
    stock_sheet = load_workbook(io.BytesIO(build_template(STOCK)))["Estoque"]
    headers = lambda s: [c.value for c in s[1]]  # noqa: E731
    assert headers(sales) == [
        "Data", "Produto", "Quantidade", "Custo (R$)", "Recebido (R$)", "Lucro (R$)", "Observação", "Recebimento",
    ]  # fmt: skip
    assert headers(stock_sheet) == [
        "Data", "Produto", "Quantidade", "Custo (R$)", "Frete (R$)", "Imposto (R$)", "Recebido (R$)", "Lucro (R$)",
        "Observação",
        "Importação",
        "Pessoal",
        "Antigo",
    ]  # fmt: skip
    assert stock_sheet["H2"].value == '=IF(OR(D2="",G2=""),"",G2-D2-N(E2)-N(F2))'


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


def test_stock_is_purchases_minus_sales_with_real_cost_and_expected_profit():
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
    # as 4 vendidas saíram do lote mais antigo (30 cada); restam 6 a 30 e 10 a 34, sem média
    assert [(lot.quantity, lot.unit_cost) for lot in fone.lots] == [(6, D("30.00")), (10, D("34.00"))]
    assert (fone.next_cost, fone.cost_of(7)) == (D("30.00"), D("214.00"))  # 6 x 30 + 1 x 34
    assert fone.unit_expected == D("70.00")
    assert fone.stock_value == D("520.00")
    assert fone.expected_profit == D("600.00")
    assert capa.available == 0
    assert list(items)[-1] == "Capa"
    assert check_sale(list(items.values()), "fone", 16).name == "Fone"
    with pytest.raises(StockError, match="Só há 16"):
        check_sale(list(items.values()), "Fone", 17)
    with pytest.raises(StockError, match="não está no estoque"):
        check_sale(list(items.values()), "Mouse", 1)


def test_each_sale_costs_what_its_units_cost():
    """Mesmo produto em duas importações com custos diferentes: nada de média e nenhum centavo sobra."""
    purchases = [
        Purchase(2, date(2026, 10, 1), "Boneco", 3, D("100"), order=1),
        Purchase(3, date(2026, 11, 1), "Boneco", 1, D("80"), order=2, tax=D("20")),
    ]
    day, sales, costs = date(2026, 11, 2), [], []
    for row in range(4):
        [item] = stock(purchases, sales)
        costs.append(item.cost_of(1))
        sales.append(Sale(row, day, "Boneco", 1, costs[-1], D("200")))
    assert costs[-1] == D("100.00")  # a única da segunda importação, com o imposto dela
    assert sum(costs) == D("200")
    assert stock(purchases, sales)[0].lots == ()


def test_register_purchase_and_sale_write_the_sheets(tmp_path):
    service = MercadoLivreService(tmp_path, TODAY)
    [p] = service.add_import([{"produto": "Fone  Bluetooth", "quantidade": 10, "custo_unitario": "32,00",
                               "recebido_unitario": "69,90"}])  # fmt: skip
    assert (p.cost, p.received) == (D("320.00"), D("699.00"))
    service.add_import([{"produto": "fone bluetooth", "quantidade": 5, "custo_unitario": "35"}])  # mesma grafia
    sale = service.add_sale("FONE BLUETOOTH", 2, "139,80", note="cliente SP")
    assert sale.product == "Fone  Bluetooth" or sale.product == "Fone Bluetooth"
    assert sale.cost == D("64.00")  # 2 x 32,00: o que custaram na primeira importação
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
    from conftest import make_client

    client = make_client(tmp_path)
    no_stock = client.post("/api/mercado-livre/vendas", json={"produto": "Fone", "quantidade": 1, "recebido": "70"})
    assert no_stock.status_code == 422
    assert "não está no estoque" in no_stock.json()["error"]["message"]

    saved = client.post(
        "/api/mercado-livre/estoque",
        json={"itens": [{"produto": "Fone", "quantidade": 3, "custo_unitario": "32", "recebido_unitario": "69,90"}]},
    )
    assert saved.status_code == 200
    assert "Importação registrada" in saved.json()["message"]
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


def test_import_splits_freight_by_unit_and_tax_by_value(tmp_path):
    service = MercadoLivreService(tmp_path, TODAY)
    a, b = service.add_import(
        [{"produto": "A", "quantidade": 2, "custo_unitario": "100"}, {"produto": "B", "quantidade": 1, "custo_unitario": "50"}],
        "10,00", "100,00", date(2026, 11, 1),
    )  # fmt: skip
    assert (a.freight, a.tax, a.full_cost) == (D("6.67"), D("80.00"), D("286.67"))  # frete: 2 de 3 unidades
    assert (b.freight, b.tax, b.full_cost) == (D("3.33"), D("20.00"), D("73.33"))  # imposto: 50 de 250 em valor
    items = {i.name: i for i in stock(service.state().purchases, [])}
    assert (items["A"].next_cost, items["B"].next_cost) == (D("143.34"), D("73.33"))
    # lido de volta da planilha: frete e imposto continuam na linha
    assert [(p.freight, p.tax) for p in read_sheet(tmp_path / "estoque.xlsx", STOCK).purchases] == [
        (D("6.67"), D("80.00")),
        (D("3.33"), D("20.00")),
    ]


def test_product_that_cost_nothing_gets_the_whole_freight_and_tax(tmp_path):
    """Caixa real: controle que só custou frete e imposto, vendido com o dinheiro liberando no mês seguinte."""
    service = MercadoLivreService(tmp_path, date(2026, 12, 7))
    [p] = service.add_import(
        [{"produto": "DualSense", "quantidade": 1, "custo_unitario": "0"}], "90,61", "146,51", date(2026, 10, 30)
    )
    assert p.full_cost == D("237.12")
    sale = service.add_sale("dualsense", 1, "1204,54", date(2026, 12, 7), release=date(2027, 1, 4))
    assert (sale.cost, sale.profit, sale.paid_on) == (D("237.12"), D("967.42"), date(2027, 1, 4))
    assert service.state().sales[0].release == date(2027, 1, 4)
    service.add_import([{"produto": "X", "quantidade": 1, "custo_unitario": "1"}])
    with pytest.raises(InvalidSaleError, match="antes da venda"):
        service.add_sale("X", 1, "10", date(2026, 12, 7), release=date(2026, 12, 1))


def test_release_day_can_change_after_the_sale(tmp_path):
    """O Mercado Pago libera antes quando o produto chega: a data muda e o dinheiro troca de mês."""
    from conftest import make_client

    client = make_client(tmp_path)
    api = "/api/mercado-livre"
    client.post(f"{api}/estoque", json={"itens": [{"produto": "Controle", "quantidade": 2, "custo_unitario": "10"}]})
    for release in ("2027-01-04", "2027-01-10"):
        client.post(
            f"{api}/vendas",
            json={"produto": "Controle", "recebido": "50", "data": "2026-11-20", "recebimento": release},
        )
    sale = next(s for s in client.get(f"{api}/resumo").json()["recent"] if s["paid_on"] == "2027-01-04")
    body = {"linha": sale["row"], "produto": "Controle"}
    saved = client.post(f"{api}/recebimento", json={**body, "recebimento": "2026-12-19"})
    assert saved.status_code == 200
    assert "19/12/2026" in saved.json()["message"]
    days = lambda: sorted(s["paid_on"] for s in client.get(f"{api}/resumo").json()["recent"])  # noqa: E731
    assert days() == ["2026-12-19", "2027-01-10"]  # só a venda escolhida muda
    # no próprio dia da venda também vale
    assert client.post(f"{api}/recebimento", json={**body, "recebimento": "2026-11-20"}).status_code == 200
    assert days() == ["2026-11-20", "2027-01-10"]
    early = client.post(f"{api}/recebimento", json={**body, "recebimento": "2026-11-19"})
    assert "antes da venda" in early.json()["error"]["message"]
    wrong_year = client.post(f"{api}/recebimento", json={**body, "recebimento": "2027-12-19"})
    assert wrong_year.status_code == 422
    assert "Confira o ano" in wrong_year.json()["error"]["message"]
    other = client.post(f"{api}/recebimento", json={**body, "produto": "Capa", "recebimento": "2026-12-19"})
    assert other.status_code == 422
    assert "a planilha mudou" in other.json()["error"]["message"]


def test_month_view_counts_profit_on_sale_and_money_on_release(tmp_path):
    from financas.mercado_livre.vendas.presenter import present_summary

    service = MercadoLivreService(tmp_path, date(2026, 12, 7))
    service.add_import([{"produto": "DualSense", "quantidade": 1, "custo_unitario": "0"}], "90,61", "146,51",
                       date(2026, 10, 30))  # fmt: skip
    service.add_import([{"produto": "Capa", "quantidade": 4, "custo_unitario": "10"}], None, "20", date(2026, 12, 2))
    service.add_sale("DualSense", 1, "1204,54", date(2026, 12, 7), release=date(2027, 1, 4))
    out = present_summary(service.state(), 2026, date(2026, 12, 7))
    dec, jan = out.cash
    assert (dec.month, jan.month) == ("2026-12", "2027-01")
    assert (dec.went_out, dec.came_in, dec.sold.profit, dec.pending) == (60.0, 0.0, 967.42, 1204.54)
    assert (jan.came_in, jan.balance, jan.sold.sales) == (1204.54, 1204.54, 0)
    assert out.to_receive == 1204.54
    st = out.import_stats
    assert (st.count, st.tax, st.freight, st.tax_per_import, st.tax_rate_pct) == (2, 166.51, 90.61, 83.26, 50.0)


def test_tax_added_later_is_split_and_summed_into_the_import(tmp_path):
    service = MercadoLivreService(tmp_path, TODAY)
    day = date(2026, 11, 19)
    service.add_import(
        [{"produto": "A", "quantidade": 1, "custo_unitario": "300"}, {"produto": "B", "quantidade": 2, "custo_unitario": "50"}],
        "40", None, day,
    )  # fmt: skip
    service.add_import([{"produto": "C", "quantidade": 1, "custo_unitario": "10"}], None, None, date(2026, 11, 20))
    service.add_tax(1, "100,00")
    service.add_tax(1, "20")  # soma ao que já foi lançado
    taxes = {p.product: p.tax for p in service.state().purchases}
    assert taxes == {"A": D("90.00"), "B": D("30.00"), "C": D("0")}
    items = {i.name: i for i in stock(service.state().purchases, [])}
    assert items["A"].next_cost == D("403.33")  # 300 + frete 13,33 (1 de 3 unidades) + imposto 90 (pelo valor)
    with pytest.raises(InvalidSaleError, match="Não há a importação #9"):
        service.add_tax(9, "10")
    # duas caixas iguais no mesmo dia continuam separadas: o imposto de uma não cai na outra
    for _ in range(2):
        service.add_import(
            [{"produto": "Figura", "quantidade": 1, "custo_unitario": "100"}], "50", None, date(2026, 11, 13)
        )
    service.add_tax(4, "30")
    figures = [(p.order, p.tax) for p in service.state().purchases if p.product == "Figura"]
    assert figures == [(3, D("0")), (4, D("30.00"))]


def test_api_tax_later(tmp_path):
    from conftest import make_client

    client = make_client(tmp_path)
    client.post(
        "/api/mercado-livre/estoque",
        json={"itens": [{"produto": "Cartas", "quantidade": 1, "custo_unitario": "148,73"}], "frete": "86,35",
              "data": "2026-11-19"},
    )  # fmt: skip
    saved = client.post("/api/mercado-livre/imposto", json={"importacao": 1, "valor": "120"})
    assert saved.status_code == 200
    assert "Imposto de R$ 120,00 lançado na importação #1" in saved.json()["message"]
    body = client.get("/api/mercado-livre/resumo").json()
    assert body["imports"][0]["tax"] == 120.0
    assert body["stock"][0]["lots"][0]["unit_cost"] == 355.08


def test_old_imports_without_number_get_one_on_the_next_import(tmp_path):
    from financas.mercado_livre.vendas.sheet import append_records

    service = MercadoLivreService(tmp_path, TODAY)
    path = service.ensure_sheet(STOCK)
    old = [Purchase(0, date(2026, 10, 30), "Velho", 1, D("0"), freight=D("5")),
           Purchase(0, date(2026, 11, 19), "Outro", 1, D("10"))]  # fmt: skip
    append_records(path, STOCK, old)
    service.add_import([{"produto": "Novo", "quantidade": 1, "custo_unitario": "1"}])
    assert [(p.product, p.order) for p in service.state().purchases] == [("Velho", 1), ("Outro", 2), ("Novo", 3)]


def test_personal_item_shares_freight_and_tax_but_stays_out_of_stock(tmp_path):
    from financas.mercado_livre.vendas.domain import imports

    service = MercadoLivreService(tmp_path, TODAY)
    items = [
        {"produto": "Brinco", "quantidade": 1, "custo_unitario": "23,34", "pessoal": True},
        {"produto": "Booster Box", "quantidade": 1, "custo_unitario": "473,23"},
    ]
    service.add_import(items, "88,29", None, date(2026, 10, 30))
    service.add_tax(1, "100")
    state = service.state()
    personal, box = state.purchases
    assert (personal.personal, personal.freight, personal.tax) == (True, D("44.14"), D("4.70"))
    assert (box.freight, box.tax, box.full_cost) == (D("44.15"), D("95.30"), D("612.68"))
    assert [i.name for i in stock(state.purchases, [])] == ["Booster Box"]
    [imp] = imports(state.purchases)
    assert (imp.units, imp.total, imp.personal) == (1, D("612.68"), D("72.18"))
