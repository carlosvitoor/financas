"""Revenda: pedidos aos fornecedores, vendas aos clientes e o lucro (dados sintéticos)."""

import json
from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from conftest import make_client
from financas.app import create_app
from financas.revenda import __main__ as entry
from financas.revenda.api import SPECS
from financas.revenda.registro.domain import Order, OrderItem, Sale, build_report, customer_name
from financas.revenda.registro.service import InvalidRecordError, RecordNotFoundError, ResaleService
from financas.revenda.registro.store import ResaleStore
from financas.settings import Settings

TODAY = date(2026, 11, 20)


def order(i, day, product="Chaveiro 3D", qty=10, cost="6.00", freight="20.00", supplier="Loja Exemplo"):
    return Order(i, date.fromisoformat(day), supplier, (OrderItem(product, qty, D(cost)),), D(freight))


def sale(i, day, customer="Ana Exemplo", product="Chaveiro 3D", qty=1, price="15.00", freight="10.00"):
    return Sale(i, date.fromisoformat(day), customer, product, qty, D(price), D(freight))


# ---- regras -------------------------------------------------------------------------------


def test_profit_is_what_came_in_minus_what_went_out():
    """Só fatos: pagou 80 (10 x 6 + 20 de frete), recebeu 40 + 22. Sem custo médio por venda."""
    report = build_report(
        [order(1, "2026-10-01")],
        [sale(2, "2026-10-05", qty=2, price="15.00"), sale(3, "2026-11-02", customer="Bruno Exemplo", price="12.00")],
    )
    [product] = report.products
    assert (product.ordered, product.sold, product.on_hand) == (10, 3, 7)
    assert (report.spent, report.received, report.profit) == (D("80.00"), D("62.00"), D("-18.00"))
    assert [(m.month, m.spent, m.received, m.profit) for m in report.months] == [
        ("2026-10", D("80.00"), D("40.00"), D("-40.00")),
        ("2026-11", D("0"), D("22.00"), D("22.00")),
    ]
    assert report.problems == []


def test_same_names_with_different_case_are_grouped():
    report = build_report(
        [
            order(1, "2026-10-01", supplier="Loja Exemplo"),
            order(2, "2026-10-09", product="chaveiro  3d", supplier="loja exemplo"),
        ],
        [sale(3, "2026-10-10", customer="ANA EXEMPLO"), sale(4, "2026-10-11")],
    )
    assert [(p.name, p.ordered) for p in report.products] == [("Chaveiro 3D", 20)]
    assert [(s.name, s.orders, s.spent, s.freight) for s in report.suppliers] == [
        ("Loja Exemplo", 2, D("160.00"), D("40.00"))
    ]
    assert [(c.name, c.sales, c.received) for c in report.customers] == [("ANA EXEMPLO", 2, D("50.00"))]


def test_selling_more_than_ordered_or_without_order_is_flagged():
    report = build_report(
        [order(1, "2026-10-01", qty=1, freight="0")],
        [sale(2, "2026-10-02", qty=2), sale(3, "2026-10-03", product="Ímã")],
    )
    assert report.problems == [
        "Chaveiro 3D: 2 vendido(s) e só 1 pedido(s). Registre o pedido que falta.",
        "Vendido sem pedido registrado, o lucro sai maior: Ímã.",
    ]


def test_everything_sold_profit_is_exact():
    """O caso real: um pedido com dois modelos e frete de R$ 30: pagou R$ 916,00, recebeu R$ 1.450,00."""
    o = Order(
        1,
        date(2026, 12, 4),
        "Fornecedor",
        (OrderItem("Modelo A", 10, D("31.00")), OrderItem("Modelo B", 36, D("16.00"))),
        D("30.00"),
    )
    sales = [
        sale(2, "2026-12-02", product="Modelo A", qty=10, price="40.00"),
        sale(3, "2026-12-02", product="Modelo B", qty=6, price="35.00"),
        sale(4, "2026-12-02", product="Modelo B", qty=5, price="35.00"),
        sale(5, "2026-12-02", product="Modelo B", qty=25, price="25.00"),
    ]
    report = build_report([o], sales)
    assert (o.units, report.spent, report.received) == (46, D("916.00"), D("1450.00"))
    assert report.profit == D("534.00")
    assert [(s.name, s.orders, s.units) for s in report.suppliers] == [("Fornecedor", 1, 46)]


def test_units_for_me_bring_no_money():
    """Pedido de 10 por 80,00: 8 vendidos, 2 ficaram comigo (cliente "Eu"), sem receber nada por eles."""
    report = build_report(
        [order(1, "2026-10-01")],
        [
            sale(2, "2026-10-05", qty=8, price="15.00"),
            sale(3, "2026-10-06", customer="eu", qty=2, price="0", freight="0"),
        ],
    )
    assert report.profit == D("50.00")  # 8 x 15 + 10 - 80
    assert [s.quantity for s in report.for_me] == [2]
    assert [c.name for c in report.customers] == ["Ana Exemplo"]  # "Eu" não é cliente
    assert report.products[0].on_hand == 0
    assert [(m.profit, m.sales, m.units) for m in report.months] == [(D("50.00"), 1, 8)]


# ---- casos de uso e arquivo ---------------------------------------------------------------


@pytest.fixture
def service(tmp_path):
    s = ResaleService(ResaleStore(tmp_path / "revenda"), TODAY)
    for name in ("Loja Exemplo", "Loja"):  # o pedido só aceita fornecedor cadastrado
        s.save_supplier(name)
    return s


def test_records_are_saved_with_their_own_ids(service, tmp_path):
    o = service.add_order(" Loja  Exemplo ", [("Chaveiro 3D", 10, "6,00")], "20,00", date(2026, 11, 1), " lote 1 ")
    s = service.add_sale("Ana Exemplo", "Chaveiro 3D", 2, "R$ 15,00")
    assert (o.id, o.supplier, o.note) == (3, "Loja Exemplo", "lote 1")  # ids 1 e 2: os fornecedores
    assert (s.id, s.day, s.freight, s.received) == (4, TODAY, D("10.00"), D("40.00"))  # frete padrão de R$ 10
    assert service.add_sale("Bruno Exemplo", "Chaveiro 3D", 1, "15", "0").freight == D("0.00")
    orders, sales = service.store.load()
    assert [x.id for x in orders] == [3]
    assert [x.id for x in sales] == [4, 5]
    assert json.loads((tmp_path / "revenda" / "revenda.json").read_text(encoding="utf-8"))["proximo_id"] == 6

    service.remove("vendas", 4)
    assert [x.id for x in service.store.load()[1]] == [5]
    with pytest.raises(RecordNotFoundError):
        service.remove("vendas", 4)


def test_old_one_product_orders_are_still_read(tmp_path):
    """Arquivo gravado antes dos pedidos com vários itens: cada pedido vira um pedido de um item."""
    folder = tmp_path / "revenda"
    folder.mkdir()
    old = {
        "proximo_id": 2,
        "pedidos": [
            {
                "id": 1,
                "data": "2026-12-01",
                "fornecedor": "Loja",
                "produto": "Chaveiro",
                "quantidade": 3,
                "custo_unitario": "5.00",
                "frete": "3.00",
            }
        ],
        "vendas": [],
    }
    (folder / "revenda.json").write_text(json.dumps(old), encoding="utf-8")
    [o], _ = ResaleStore(folder).load()
    assert (o.items, o.total) == ((OrderItem("Chaveiro", 3, D("5.00")),), D("18.00"))


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("", [("Chaveiro", 1, "6")], "0"), "Informe o fornecedor."),
        (("Loja", [], "0"), "Inclua pelo menos um item no pedido."),
        (("Loja", [(" ", 1, "6")], "0"), "Informe o produto."),
        (("Loja", [("Chaveiro", 0, "6")], "0"), "A quantidade deve ser maior que zero."),
        (("Loja", [("Chaveiro", 1, "seis")], "0"), "Valor de custo por unidade inválido. Use, por exemplo, 12,50."),
        (("Loja", [("Chaveiro", 1, "6")], "-1"), "O frete não pode ser negativo."),
        (("Loja", [("Chaveiro", 1, "6"), ("chaveiro ", 2, "6")], "0"), "O mesmo custo aparece duas vezes"),
        (("Sem Cadastro", [("Chaveiro", 1, "6")], "0"), "Sem Cadastro não está no cadastro"),
    ],
)
def test_invalid_orders_are_refused(service, args, message):
    with pytest.raises(InvalidRecordError, match=message):
        service.add_order(*args)


def test_sale_to_me_only_needs_the_quantity(service):
    s = service.add_sale(" EU ", "Chaveiro", 3, "99", "10")  # preço e frete são ignorados
    assert (s.customer, s.quantity, s.unit_price, s.freight, s.received, s.for_me) == ("Eu", 3, 0, 0, 0, True)


def test_invalid_sale_is_refused(service):
    with pytest.raises(InvalidRecordError, match=r"Informe o cliente\."):
        service.add_sale(" ", "Chaveiro", 1, "15")
    with pytest.raises(InvalidRecordError, match=r"Informe o preço por unidade\."):
        service.add_sale("Ana", "Chaveiro", 1)


def test_scheduled_sale_and_order_become_facts_only_on_the_day(service):
    """Venda e pedido marcados: a receber e a pagar; não entram no lucro nem no mês até o dia chegar."""
    service.add_order("Loja", [("", 10, "6")], "0", date(2026, 11, 1))
    service.add_order("Loja", [("", 5, "8")], "10", date(2026, 11, 22))
    s = service.add_sale("Ana Exemplo", "", 2, "15", "0", date(2026, 11, 23))
    assert s.day == date(2026, 11, 23)
    now = service.report()
    assert (now.spent, now.received, now.profit) == (D("60"), D("0"), D("-60"))
    assert ([o.total for o in now.next_orders], [x.received for x in now.next_sales]) == ([D("50")], [D("30")])
    later = ResaleService(service.store, date(2026, 11, 23)).report()
    assert (later.spent, later.received, later.next_orders, later.next_sales) == (D("110"), D("30"), [], [])


def test_each_sale_belongs_to_an_order_and_each_order_has_its_profit(service):
    """Vendeu quanto, sobrou quanto e lucrou quanto em cada pedido; a soma dos pedidos é o lucro total."""
    first = service.add_order("Loja", [("", 10, "6")], "5", date(2026, 11, 1))
    second = service.add_order("Loja", [("", 10, "8")], "0", date(2026, 11, 5))
    service.add_sale("Ana Exemplo", "", 8, "10", "3", date(2026, 11, 6))  # sem escolha: o mais antigo
    service.add_sale("Eu", "", 1, day=date(2026, 11, 6))
    service.add_sale("Bia Exemplo", "", 4, "10", "2", date(2026, 11, 7))  # 1 do primeiro + 3 do segundo
    service.add_sale("Caio Exemplo", "", 2, "12", "0", date(2026, 11, 2), order_id=second.id)  # escolhido
    r = service.report()
    a, b = r.by_order[first.id], r.by_order[second.id]
    assert (a.sold, a.for_me, a.left, a.received, a.profit) == (9, 1, 0, D("95"), D("30"))  # 83 + 12 - 65
    assert (b.sold, b.for_me, b.left, b.received, b.profit) == (5, 0, 5, D("54"), D("-26"))  # 24 + 30 - 80
    assert a.profit + b.profit == r.profit
    with pytest.raises(InvalidRecordError, match="não existe mais"):
        service.add_sale("Ana Exemplo", "", 1, "10", order_id=999)


def test_selling_before_the_order_arrives_is_not_a_problem(service):
    order = service.add_order("Loja", [("", 10, "6")], "0", date(2026, 11, 22))
    service.add_sale("Ana Exemplo", "", 4, "10", "0", date(2026, 11, 20))
    r = service.report()
    assert r.problems == []
    assert (r.by_order[order.id].left, r.by_order[order.id].profit) == (6, D("-20"))
    service.add_sale("Ana Exemplo", "", 9, "10", "0", date(2026, 11, 20))  # 13 vendidos, 10 pedidos
    r = service.report()
    assert "13 vendido(s) e só 10 pedido(s)" in r.problems[0]
    assert [p.units for p in r.parts if p.order_id is None] == [3]


def test_order_can_be_scheduled_for_a_future_day(service):
    """Pedido combinado com o fornecedor para daqui a dois dias."""
    assert service.add_order("Loja", [("Chaveiro", 1, "6")], "0", date(2026, 11, 22)).day == date(2026, 11, 22)


# ---- API ----------------------------------------------------------------------------------


def test_api_registers_orders_and_sales_and_summarizes(tmp_path):
    client = make_client(tmp_path)
    client.post("/api/revenda/fornecedores", json={"nome": "Loja Exemplo"})
    empty = client.get("/api/revenda/resumo").json()
    assert (empty["totals"]["orders"], empty["totals"]["sales"], empty["default_freight"]) == (0, 0, 10.0)

    saved = client.post(
        "/api/revenda/pedidos",
        json={
            "fornecedor": "Loja Exemplo",
            "itens": [{"produto": "Chaveiro 3D", "quantidade": 10, "custo_unitario": "6,00"}],
            "frete": "20,00",
            "data": "2026-11-01",
        },
    )
    assert saved.json() == {"message": "Pedido registrado: 10x Chaveiro 3D a R$ 6,00 de Loja Exemplo, total R$ 80,00."}
    saved = client.post(
        "/api/revenda/vendas",
        json={
            "cliente": "Ana Exemplo",
            "produto": "Chaveiro 3D",
            "quantidade": 2,
            "preco_unitario": "15,00",
            "data": "2026-11-02",
        },
    )
    assert saved.json() == {"message": "Venda registrada: 2x Chaveiro 3D para Ana Exemplo, recebido R$ 40,00."}

    body = client.get("/api/revenda/resumo").json()  # o resumo muda logo depois de salvar (sem cache velho)
    t = body["totals"]
    assert (t["profit"], t["received"], t["spent"], t["on_hand"]) == (-40.0, 40.0, 80.0, 8)
    assert (t["freight_charged"], t["freight_paid"], t["units_ordered"], t["units_sold"]) == (10.0, 20.0, 10, 2)
    assert body["customers"][0] == {
        "name": "Ana Exemplo",
        "sales": 1,
        "units": 2,
        "received": 40.0,
        "last_sale": "2026-11-02",
    }

    saved = client.post(
        "/api/revenda/vendas", json={"cliente": "Eu", "produto": "Chaveiro 3D", "quantidade": 3, "data": "2026-11-03"}
    )
    assert saved.json() == {"message": "Registrado: 3x Chaveiro 3D ficou com você."}
    after = client.get("/api/revenda/resumo").json()
    t = after["totals"]
    assert (t["profit"], t["for_me_units"], t["sales"], t["units_sold"]) == (-40.0, 3, 1, 2)
    assert (after["self_name"], after["sales"][0]["for_me"], len(after["customers"])) == ("Eu", True, 1)
    client.delete(f"/api/revenda/vendas/{after['sales'][0]['id']}")

    sale_id = body["sales"][0]["id"]
    assert client.delete(f"/api/revenda/vendas/{sale_id}").json() == {"message": "Venda apagada."}
    assert client.delete(f"/api/revenda/vendas/{sale_id}").status_code == 404
    order_id = body["orders"][0]["id"]
    assert client.delete(f"/api/revenda/pedidos/{order_id}").json() == {"message": "Pedido apagado."}
    assert client.get("/api/revenda/resumo").json()["totals"]["orders"] == 0


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        ("MARIA SOUZA DE ALMEIDA", "Maria Almeida"),
        ("  diego  augusto de exemplo ", "Diego Exemplo"),
        ("Ana Exemplo", "Ana Exemplo"),
        ("bruno", "Bruno"),
        ("eu", "Eu"),
    ],
)
def test_customer_is_saved_with_first_and_last_name(typed, saved):
    assert customer_name(typed) == saved


def test_order_follows_the_supplier_rule(service):
    """Loja Tabela: R$ 25 ou R$ 30 por chaveiro, mínimo 10; o frete é livre e o tipo de chaveiro não importa."""
    service.save_supplier("Loja Tabela", "25; 30", 10)
    o = service.add_order(" loja tabela ", [("", 10, "30")], "30", date(2026, 11, 1))
    assert (o.supplier, o.items[0].product, o.total) == ("Loja Tabela", "Chaveiro", D("330.00"))
    with pytest.raises(
        InvalidRecordError, match=r"Loja Tabela cobra R\$ 25,00 ou R\$ 30,00 por unidade, não R\$ 40,00\."
    ):
        service.add_order("Loja Tabela", [("", 10, "40")], "30")
    for typed in ("", "20", "87,50"):  # o frete é o digitado, sem regra
        assert service.add_order("Loja Tabela", [("", 10, "25")], typed).freight == D((typed or "0").replace(",", "."))
    with pytest.raises(InvalidRecordError, match=r"O pedido mínimo de Loja Tabela é 10 un\. \(este tem 9\)\."):
        service.add_order("Loja Tabela", [("", 9, "30")], "30")
    # o mesmo chaveiro com custos diferentes no mesmo pedido (ex.: 20 a 40 + 21 a 25)
    service.save_supplier("Loja Livre")
    mixed = service.add_order("Loja Livre", [("", 20, "40"), ("", 21, "25")], "35")
    assert (mixed.units, mixed.total) == (41, D("1360.00"))


def test_api_edits_orders_and_sales(tmp_path):
    client = make_client(tmp_path)
    client.post("/api/revenda/fornecedores", json={"nome": "Loja"})
    order = {"fornecedor": "Loja", "itens": [{"quantidade": 10, "custo_unitario": "6"}], "data": "2026-11-01"}
    client.post("/api/revenda/pedidos", json=order)
    client.post(
        "/api/revenda/vendas",
        json={"cliente": "ANA MARIA EXEMPLO", "quantidade": 2, "preco_unitario": "15", "data": "2026-11-02"},
    )
    body = client.get("/api/revenda/resumo").json()
    assert (body["product"], body["sales"][0]["customer"], body["sales"][0]["product"]) == (
        "Chaveiro",
        "Ana Exemplo",
        "Chaveiro",
    )

    order_id, sale_id = body["orders"][0]["id"], body["sales"][0]["id"]
    edited = client.put(f"/api/revenda/pedidos/{order_id}", json={**order, "frete": "10"})
    assert edited.json() == {"message": "Pedido alterado: 10x Chaveiro a R$ 6,00 de Loja, total R$ 70,00."}
    sale = {"cliente": "Ana Exemplo", "quantidade": 3, "preco_unitario": "15", "frete": "0", "data": "2026-11-02"}
    assert client.put(f"/api/revenda/vendas/{sale_id}", json=sale).json() == {
        "message": "Venda alterada: 3x Chaveiro para Ana Exemplo, recebido R$ 45,00."
    }
    after = client.get("/api/revenda/resumo").json()
    assert ([o["id"] for o in after["orders"]], after["orders"][0]["total"]) == ([order_id], 70.0)  # o mesmo id
    assert ([s["id"] for s in after["sales"]], after["sales"][0]["quantity"]) == ([sale_id], 3)
    assert client.put("/api/revenda/vendas/999", json=sale).status_code == 404


def test_supplier_registry_create_edit_rename_and_remove(tmp_path):
    """Cadastro de fornecedores: como cobra; renomear muda os pedidos dele; apagar não mexe nos pedidos."""
    client = make_client(tmp_path)
    ResaleStore(tmp_path / "revenda").add_order(
        Order(0, date(2026, 11, 1), "Provisório", (OrderItem("Chaveiro", 1, D("6")),), D("0"))
    )  # pedido antigo, de antes do cadastro
    unregistered = client.get("/api/revenda/resumo").json()["registry"]
    assert [(s["id"], s["name"], s["orders"]) for s in unregistered] == [(0, "Provisório", 1)]  # para cadastrar

    saved = client.post(
        "/api/revenda/fornecedores",
        json={"nome": "Provisório", "custos_unitarios": "25; 30,50; 25", "minimo": 10},
    )
    assert saved.json() == {"message": "Fornecedor Provisório cadastrado."}
    [s] = client.get("/api/revenda/resumo").json()["registry"]
    assert (s["unit_costs"], s["min_units"], s["orders"]) == (
        [25.0, 30.5],
        10,
        1,
    )

    renamed = client.post(
        "/api/revenda/fornecedores",
        json={
            "id": s["id"],
            "nome": "Loja Exemplo",
            "nomes_pix": "loja  exemplo; LOJA",
        },
    )
    assert renamed.json() == {"message": "Fornecedor salvo: Provisório agora é Loja Exemplo, também nos pedidos."}
    body = client.get("/api/revenda/resumo").json()
    assert body["orders"][0]["supplier"] == "Loja Exemplo"
    assert body["registry"][0]["pix_names"] == ["LOJA EXEMPLO", "LOJA"]

    other = client.post("/api/revenda/fornecedores", json={"nome": "Outra"}).json()
    assert other == {"message": "Fornecedor Outra cadastrado."}
    clash = client.post("/api/revenda/fornecedores", json={"id": s["id"], "nome": " outra "})
    assert clash.status_code == 422
    assert client.post("/api/revenda/fornecedores", json={"id": 999, "nome": "Y"}).status_code == 404

    assert client.delete(f"/api/revenda/fornecedores/{s['id']}").status_code == 200
    after = client.get("/api/revenda/resumo").json()
    assert [(r["id"] == 0, r["name"]) for r in after["registry"]] == [(False, "Outra"), (True, "Loja Exemplo")]
    assert after["totals"]["orders"] == 1  # o pedido continua


def test_api_refuses_invalid_input(tmp_path):
    response = make_client(tmp_path).post(
        "/api/revenda/vendas", json={"cliente": "Ana", "produto": "Chaveiro", "preco_unitario": "abc"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["message"] == "Valor de preço por unidade inválido. Use, por exemplo, 12,50."


# ---- roda sozinho -------------------------------------------------------------------------


def test_revenda_runs_alone(tmp_path, monkeypatch):
    config = tmp_path / "settings.json"
    config.write_text(
        json.dumps(
            {
                "sources": {"revenda": str(tmp_path / "revenda"), "processed": str(tmp_path / "processado")},
                "open_browser": False,
            }
        )
    )
    client = TestClient(create_app(Settings.load(config), modules=SPECS))
    assert [m["id"] for m in client.get("/api/modules").json()] == ["revenda"]
    assert client.get("/api/revenda/resumo").status_code == 200
    assert client.get("/api/mercado-livre/resumo").status_code == 404

    served = {}
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **options: served.update(app=app, **options))
    monkeypatch.setattr("sys.argv", ["financas.revenda", "--config", str(config), "--porta", "9126"])
    entry.main()
    assert served["port"] == 9126
    assert [m.id for m in served["app"].state.modules] == ["revenda"]
