"""Mapear Pix sobre uma conta sintética: quem é cada pessoa e o papel de cada Pix (venda só com fornecedor perto)."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from conftest import make_client
from financas.analise.pix import service
from financas.analise.pix.service import AUTO, CHECK, PIX, YOU, RoleStore, build_map
from financas.gastos.conta.analysis import Account
from financas.gastos.conta.classify import classify
from financas.gastos.conta.models import Entry

HOLDER = "JOAO EXEMPLO DA SILVA"
CONTA_RULES = {
    "entrada": {"DIEGO EXEMPLO ALVES": "Compradores", "MAE EXEMPLO SANTOS@280.00": "Ajuda da família"},
    "saida": {"MARIA EXEMPLO SOUZA": "Fornecedores"},
}


def e(day, kind, description, amount):
    return Entry(date.fromisoformat(day), kind, description, D(amount))


ENTRIES = [
    e("2026-10-01", "PIX RECEBIDO", "MAE EXEMPLO SANTOS", "280.00"),  # ajuda fixa (regra por valor)
    e("2026-10-02", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "360.00"),  # venda: fornecedor 3 dias depois
    e("2026-10-05", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-120.00"),  # fornecedor
    e("2026-10-08", "PIX ENVIADO", HOLDER, "-100.00"),  # ida e volta entre contas suas: fica de fora
    e("2026-10-09", "PIX RECEBIDO", HOLDER, "100.00"),
    e("2026-10-20", "PIX RECEBIDO", "BRUNO EXEMPLO LIMA", "85.00"),  # ninguém sabe; sem fornecedor perto
    e("2026-11-01", "PIX RECEBIDO", "MAE EXEMPLO SANTOS", "280.00"),
    e("2026-11-03", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "200.00"),  # cliente, mas sem fornecedor perto
    e("2026-11-21", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "18.00"),  # cliente, fornecedor perto, valor de amigo
    e("2026-11-05", "PIX ENVIADO", "CARLA EXEMPLO NUNES", "-50.00"),  # Pix para pessoa
    e("2026-11-09", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1000.00"),  # empresa por QR: fica de fora
    e("2026-11-15", "PIX RECEBIDO", "MAE EXEMPLO SANTOS", "150.00"),  # outro valor da mãe: avulsa
    e("2026-11-20", "PIX RECEBIDO", "BRUNO EXEMPLO LIMA", "110.00"),  # valor de revenda + fornecedor perto
    e("2026-11-20", "PIX RECEBIDO", "BRUNO EXEMPLO LIMA", "110.00"),  # outro igual no mesmo dia
    e("2026-11-22", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-300.00"),
]


@pytest.fixture
def moves():
    return classify(sorted(ENTRIES, key=lambda x: x.day), CONTA_RULES, HOLDER)


@pytest.fixture
def store(tmp_path, moves):
    """A mãe marcada como avulsa (os R$ 280 dela seguem pessoal pela sugestão do valor); o resto vem das sugestões."""
    store = RoleStore(tmp_path)
    store.save_many([("entrada", "MAE EXEMPLO SANTOS", "avulsa")])
    return store


def by_day(pix_map):
    return [(p.day.isoformat(), p.name, p.value, p.role, p.source) for p in sorted(pix_map.pix, key=lambda p: p.day)]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("360", True),
        ("110", True),
        ("85", True),
        ("175", True),
        ("180", True),  # 3 x 35 + 3 x 25: modelos misturados
        ("60", True),  # 35 + 25
        ("25", False),  # 25 só para quem você liberou (o normal é 30 ou 35)
        ("101", False),
        ("12", False),
        ("10", False),
    ],
)
def test_resale_amount(value, expected):
    assert service.resale_amount(D(value)) is expected


def test_people_get_guesses_from_the_account(moves):
    pix_map = build_map(moves, {"entrada": {}, "saida": {}, PIX: {}})
    people = {(p.direction, p.name): p for p in pix_map.people}
    assert set(people) == {
        ("entrada", "Mae Exemplo Santos"),
        ("entrada", "Diego Exemplo Alves"),
        ("entrada", "Bruno Exemplo Lima"),
        ("saida", "Maria Exemplo Souza"),
        ("saida", "Carla Exemplo Nunes"),
    }
    assert people[("entrada", "Diego Exemplo Alves")].suggestion == "cliente"
    assert people[("saida", "Maria Exemplo Souza")].suggestion == "fornecedor"
    assert people[("saida", "Carla Exemplo Nunes")].suggestion == "pessoal"
    mom = people[("entrada", "Mae Exemplo Santos")]
    assert mom.suggestion is None  # só os R$ 280 têm palpite (a ajuda)
    assert [(a.value, a.suggestion) for a in mom.amounts] == [(D("280.00"), "pessoal"), (D("150.00"), None)]
    # nada marcado ainda e as sugestões já valem: só ficam sem papel o Bruno sem fornecedor perto
    # e os R$ 150 da mãe; o que não bate (cliente com valor de amigo, palpites) fica para conferir
    assert (pix_map.pending, pix_map.to_check) == (2, 4)
    assert next(p for p in pix_map.pix if p.day == date(2026, 10, 2)).source == AUTO  # comprador -> venda


def test_each_pix_gets_its_role_with_a_supplier_nearby(moves, store):
    pix_map = build_map(moves, store.load())
    assert by_day(pix_map) == [
        ("2026-10-01", "Mae Exemplo Santos", D("280.00"), "pessoal", AUTO),
        ("2026-10-02", "Diego Exemplo Alves", D("360.00"), "cliente", AUTO),  # fornecedor 3 dias depois
        ("2026-10-05", "Maria Exemplo Souza", D("120.00"), "fornecedor", AUTO),
        ("2026-10-20", "Bruno Exemplo Lima", D("85.00"), None, ""),  # fornecedor a 15 dias: não é venda
        ("2026-11-01", "Mae Exemplo Santos", D("280.00"), "pessoal", AUTO),
        ("2026-11-03", "Diego Exemplo Alves", D("200.00"), "avulsa", CHECK),  # cliente, mas amigo
        ("2026-11-05", "Carla Exemplo Nunes", D("50.00"), "pessoal", AUTO),
        ("2026-11-15", "Mae Exemplo Santos", D("150.00"), "avulsa", AUTO),
        ("2026-11-20", "Bruno Exemplo Lima", D("110.00"), "cliente", CHECK),  # palpite: valor de revenda
        ("2026-11-20", "Bruno Exemplo Lima", D("110.00"), "cliente", CHECK),
        ("2026-11-21", "Diego Exemplo Alves", D("18.00"), "avulsa", CHECK),  # valor de amigo
        ("2026-11-22", "Maria Exemplo Souza", D("300.00"), "fornecedor", AUTO),
    ]
    assert (pix_map.pending, pix_map.to_check) == (1, 4)
    diego = next(p for p in pix_map.pix if p.day == date(2026, 10, 2))
    assert (diego.reason, diego.resale_amount) == ("valor de revenda e Pix para Maria Exemplo Souza em 05/10", True)
    assert [(n.name, n.value) for n in diego.near] == [("Maria Exemplo Souza", D("120.00"))]
    twins = [p.id for p in pix_map.pix if p.day == date(2026, 11, 20)]
    assert sorted(twins) == [
        "2026-11-20|entrada|BRUNO EXEMPLO LIMA|110.00|1",
        "2026-11-20|entrada|BRUNO EXEMPLO LIMA|110.00|2",
    ]


def test_your_mark_on_one_pix_wins(moves, store):
    friend = "2026-11-03|entrada|DIEGO EXEMPLO ALVES|200.00|1"
    store.save_many([(PIX, friend, "cliente"), (PIX, "2026-10-20|entrada|BRUNO EXEMPLO LIMA|85.00|1", "avulsa")])
    pix_map = build_map(moves, store.load())
    marked = next(p for p in pix_map.pix if p.id == friend)
    assert (marked.role, marked.source, marked.person_role) == ("cliente", YOU, "cliente")
    assert (pix_map.pending, pix_map.to_check) == (0, 3)
    assert pix_map.totals["entrada"] == {
        "pessoal": D("560.00"),
        "cliente": D("780.00"),  # 360 + 200 + 2 x 110
        "avulsa": D("253.00"),  # 150 da mãe + 85 do Bruno + 18 do Diego
    }
    assert pix_map.totals["saida"] == {"fornecedor": D("420.00"), "pessoal": D("50.00")}


def test_supplier_marked_on_one_pix_also_counts_as_nearby(moves, tmp_path):
    store = RoleStore(tmp_path)
    store.save_many(
        [
            ("entrada", "DIEGO EXEMPLO ALVES", "cliente"),
            (PIX, "2026-11-05|saida|CARLA EXEMPLO NUNES|50.00|1", "fornecedor"),  # dessa vez, comprou dela
        ]
    )
    pix_map = build_map(moves, store.load())
    diego = next(p for p in pix_map.pix if p.day == date(2026, 11, 3))
    assert (diego.role, diego.source, diego.reason) == (
        "cliente",
        AUTO,
        "valor de revenda e Pix para Carla Exemplo Nunes em 05/11",
    )


def test_client_at_cost_has_its_own_price_table(tmp_path):
    """Quem compra a preço de custo paga unidades de 25 e/ou 40 + frete; o de 35 não vale para ele."""
    entries = [
        e("2026-11-01", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-500.00"),
        e("2026-11-02", "PIX RECEBIDO", "LUIZA EXEMPLO COSTA", "145.00"),  # 2 x 25 + 2 x 40 + 15
        e("2026-11-03", "PIX RECEBIDO", "LUIZA EXEMPLO COSTA", "70.00"),  # 2 x 35: preço de cliente, não de custo
    ]
    moves = classify(entries, CONTA_RULES, HOLDER)
    store = RoleStore(tmp_path)
    store.save_many([("entrada", "LUIZA EXEMPLO COSTA", "cliente_custo")])
    pix = {p.value: p for p in build_map(moves, store.load()).pix}
    assert (pix[D("145.00")].role, pix[D("145.00")].source, pix[D("145.00")].resale_amount) == (
        "cliente_custo",
        AUTO,
        True,
    )
    assert (pix[D("70.00")].role, pix[D("70.00")].source, pix[D("70.00")].resale_amount) == ("avulsa", CHECK, False)
    assert service.resale_amount(D("145"), service.COST_UNITS)
    assert not service.resale_amount(D("70"), service.COST_UNITS)
    assert service.resale_amount(D("70"))  # na tabela de quem dá lucro, 70 fecha (2 x 35)


def test_resale_view_from_the_mapped_pix(moves, store):
    """Vendas = Pix com papel de cliente (até os para conferir); custo = Pix para fornecedor; o resto fica fora."""
    view = service.resale_view(build_map(moves, store.load()).pix)
    assert [(m.month, m.sales, m.suppliers, m.result, m.sales_count, len(m.clients)) for m in view.months] == [
        ("2026-10", D("360.00"), D("120.00"), D("240.00"), 1, 1),
        ("2026-11", D("220.00"), D("300.00"), D("-80.00"), 2, 1),  # Diego mandou avulsa: não é venda
    ]
    assert [(p.name, p.count, p.total) for p in view.clients] == [
        ("Diego Exemplo Alves", 1, D("360.00")),
        ("Bruno Exemplo Lima", 2, D("220.00")),
    ]
    assert [(p.name, p.count, p.total) for p in view.suppliers] == [("Maria Exemplo Souza", 2, D("420.00"))]
    assert (view.sales, view.suppliers_total, view.at_cost) == (D("580.00"), D("420.00"), D("0"))


def test_orders_from_the_supplier_pix(moves, store):
    """Pedido = 25 por unidade + 30 de frete; o que não fecha é a sobra, para você lembrar o que era."""
    pix = build_map(moves, store.load()).pix
    big = "2026-11-22|saida|MARIA EXEMPLO SOUZA|300.00|1"
    found = service.orders(pix, {big: "1 unidade de 40"})
    # fora da tabela do fornecedor: o máximo de unidades de 25 depois do frete e a sobra
    assert [(o.day.isoformat(), o.value, o.kind, o.units, o.remainder) for o in found] == [
        ("2026-11-22", D("300.00"), service.OFF, 10, D("20.00")),
        ("2026-10-05", D("120.00"), service.OFF, 3, D("15.00")),
    ]
    assert found[0].note == "1 unidade de 40"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("530", (20, D(25), D(30))),  # mínimo de 20 a 25
        ("520", (20, D(25), D(20))),  # o mesmo, com o frete de 20 do começo do ano
        ("330", (10, D(30), D(30))),  # mínimo de 10 a 30
        ("605", (23, D(25), D(30))),  # acima do mínimo
        ("480", (15, D(30), D(30))),  # 15 a 30 (de 10 a 19 o preço é 30)
        ("280", None),  # 250: 10 a 25 não existe (de 10 a 19 é a 30)
        ("120", None),
    ],
)
def test_supplier_price_table(value, expected):
    assert service.read_order(D(value)) == expected


@pytest.fixture
def batch(tmp_path):
    """Pedidos acima do mínimo procuram clientes; o do mínimo e o fora da tabela ficam para depois."""
    entries = [
        e("2026-11-01", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "735.00"),  # 21 x 35
        e("2026-11-02", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-555.00"),  # 21 x 25 + 30: fecha com o Diego
        e("2026-11-05", "PIX RECEBIDO", "BRUNO EXEMPLO LIMA", "110.00"),  # 3 ou 4 un.
        e("2026-11-06", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-580.00"),  # 22 x 25 + 30: não fecha sozinho
        e("2026-11-07", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-530.00"),  # mínimo: 20 x 25 + 30
        e("2026-11-08", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-20.00"),  # menor que o frete
    ]
    moves = classify(entries, CONTA_RULES, HOLDER)
    store = RoleStore(tmp_path)
    store.save_many([("entrada", "BRUNO EXEMPLO LIMA", "cliente")])
    return build_map(moves, store.load()).pix


def test_each_client_pix_goes_to_the_next_order(batch):
    """O cliente paga antes ou no dia: o Pix vai para o próximo pedido; fora da tabela não recebe ninguém."""
    tiny, minimum, open_, first = service.orders(batch, {})
    assert (first.kind, first.units, first.source, [c.name for c in first.clients], first.closes) == (
        service.ABOVE,
        21,
        AUTO,
        ["Diego Exemplo Alves"],  # pagou em 01/11, pedido em 02/11
        True,  # R$ 735 pode ser 21 un.
    )
    assert (open_.units, open_.source, [c.name for c in open_.clients], open_.closes, open_.for_me) == (
        22,
        AUTO,
        ["Bruno Exemplo Lima"],  # pagou em 05/11, pedido em 06/11
        True,  # cabe no pedido: o que faltou ficou com você
        19,  # 22 - 3
    )
    # o mínimo ficou sem clientes; os Pix perto aparecem como candidatos, dizendo em que pedido estão
    assert (minimum.kind, minimum.clients) == (service.MINIMUM, [])
    assert [(c.name, c.fitted_to) for c in minimum.candidates] == [
        ("Diego Exemplo Alves", date(2026, 11, 2)),
        ("Bruno Exemplo Lima", date(2026, 11, 6)),
    ]
    assert (tiny.kind, tiny.units, tiny.remainder, tiny.clients, tiny.candidates) == (
        service.OFF,
        0,
        D("-10.00"),
        [],
        [],
    )


def test_late_payer_and_client_aside(batch):
    """Quem paga depois vai para o pedido de até 3 dias antes; à parte não é encaixado, só candidato."""
    late = {"BRUNO EXEMPLO LIMA": {service.LATE_FLAG: "1"}}
    _tiny, _minimum, open_, first = service.orders(batch, {}, None, late)
    assert [c.name for c in first.clients] == ["Diego Exemplo Alves", "Bruno Exemplo Lima"]  # 05/11 -> pedido de 02/11
    assert open_.clients == []
    aside = {"BRUNO EXEMPLO LIMA": {service.ASIDE_FLAG: "1"}}
    _tiny, _minimum, open_, first = service.orders(batch, {}, None, aside)
    assert (open_.clients, [(c.name, c.fitted_to) for c in open_.candidates]) == (
        [],
        [("Diego Exemplo Alves", date(2026, 11, 2)), ("Bruno Exemplo Lima", None)],  # à parte: sem pedido
    )
    assert [c.name for c in first.candidates] == ["Bruno Exemplo Lima"]


def test_same_day_orders_become_one():
    """Dois Pix ao fornecedor no mesmo dia são um pedido só: 35 + 27 = 62 un."""
    entries = [
        e("2026-03-05", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "350.00"),
        e("2026-03-06", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-895.00"),  # 35 x 25 + 20
        e("2026-03-06", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-695.00"),  # 27 x 25 + 20
    ]
    pix = build_map(classify(entries, CONTA_RULES, HOLDER), {"entrada": {}, "saida": {}, PIX: {}}).pix
    [order] = service.orders(pix, {})
    assert (order.units, order.value, order.freight, order.parts, order.kind) == (
        62,
        D("1590.00"),
        D("40"),
        [D("895.00"), D("695.00")],
        service.ABOVE,
    )
    assert [c.name for c in order.clients] == ["Diego Exemplo Alves"]
    # escolha guardada no id do segundo Pix do dia também vale para o pedido juntado
    second = order.ids[1]
    [order] = service.orders(pix, {}, {second: [order.clients[0].id]})
    assert (order.source, len(order.clients)) == (YOU, 1)


def test_unnamed_pix_goes_to_the_closest_order(tmp_path):
    entries = [
        e("2026-11-02", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-555.00"),
        e("2026-11-09", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-555.00"),
        e("2026-11-08", "PIX RECEBIDO", "", "200.00"),  # sem nome, um dia antes do segundo pedido
    ]
    moves = classify(entries, CONTA_RULES, HOLDER)
    store = RoleStore(tmp_path)
    unnamed = next(p for p in build_map(moves, store.load()).pix if "SEM NOME" in p.key)
    store.save_many([(PIX, unnamed.id, "cliente")])
    late_order, early_order = service.orders(build_map(moves, store.load()).pix, {})
    assert ([c.unnamed for c in late_order.clients], early_order.clients) == ([True], [])
    # com o pedido do dia seguinte longe, ele vai para o de antes (o mais próximo, mesmo pagando depois)
    entries[1] = e("2026-11-20", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-555.00")
    moves = classify(entries, CONTA_RULES, HOLDER)
    late_order, early_order = service.orders(build_map(moves, store.load()).pix, {})
    assert ([c.unnamed for c in early_order.clients], late_order.clients) == ([True], [])


def test_fixed_price_makes_the_quantity_exact(batch):
    """Cliente que paga sempre 35 e sem frete: R$ 735 é 21 un., e não "21 ou 22 ou 23..."."""
    assert service.unit_options(D("735"), "cliente") != [21]
    assert service.unit_options(D("735"), "cliente", ((D(35),), D(0))) == [21]
    assert service.unit_options(D("115"), "cliente", ((D(35),), None)) == [3]  # 3 x 35 + 10 (frete qualquer)
    assert service.unit_options(D("110"), "cliente", ((D(35),), None)) == []  # não fecha a 35
    # quem pode pagar 25: R$ 110 vira 4 un. (4 x 25 + 10) além de 3 un. (2 x 35 + 30 + 10)
    assert service.unit_options(D("110"), "cliente", ((D(25), D(30), D(35)), None)) == [3, 4]
    assert service.fixed_price({"DIEGO": {"unidade": "35", "frete": "0"}}, "DIEGO") == ((D(35),), D(0))
    assert service.fixed_price({"DIEGO": {"unidade": "35,25,30", "frete": ""}}, "DIEGO") == (
        (D(25), D(30), D(35)),
        None,
    )
    assert service.fixed_price({}, "DIEGO") is None
    found = service.orders(batch, {}, None, {"DIEGO EXEMPLO ALVES": {"unidade": "35", "frete": "0"}})
    diego = next(c for o in found for c in o.clients if c.name == "Diego Exemplo Alves")
    assert diego.options == [21]


def test_rest_is_freight():
    """Sempre 35, o que sobrar é frete: 190 = 5 un. (+15)."""
    rest = ((D(35),), service.REST)
    assert service.unit_options(D("190"), "cliente", rest) == [5]
    assert service.unit_options(D("20"), "cliente", rest) == []
    assert service.fixed_price({"T": {"unidade": "35", "frete": "resto"}}, "T") == rest


def test_your_reading_of_one_pix_wins(batch):
    """Na aba Quantidades você diz o preço e o frete de um Pix: a quantidade dele fica exata."""
    bruno = "2026-11-05|entrada|BRUNO EXEMPLO LIMA|110.00|1"
    sold = service.client_sales(batch, {}, {bruno: {"unidade": "25", "frete": "10"}})
    assert (sold[bruno].options, sold[bruno].reading) == ([4], ((D(25),), D(10)))
    # a leitura vence o preço do cliente
    sold = service.client_sales(
        batch, {"BRUNO EXEMPLO LIMA": {"unidade": "35", "frete": ""}}, {bruno: {"unidade": "25", "frete": "10"}}
    )
    assert sold[bruno].options == [4]
    assert service.client_sales(batch, {}, {})[bruno].reading is None


def test_api_reading_of_one_pix(tmp_path, monkeypatch, moves):
    account = Account(moves, ["2026-10", "2026-11"], date(2026, 11, 30), [])
    monkeypatch.setattr(service, "load_account", lambda _ctx: (SimpleNamespace(problems=[]), account))
    client = make_client(tmp_path)
    body = client.get("/api/pix/resumo").json()
    assert body["reading_freights"] == [0.0, 5.0, 10.0, 15.0]
    pix = next(s for s in body["sales"] if s["value"] == 360.0)
    saved = client.post("/api/pix/unidades", json={"id": pix["id"], "unidade": "35", "frete": "10"})
    assert saved.json() == {"message": "Leitura do Pix salva."}
    pix = next(s for s in client.get("/api/pix/resumo").json()["sales"] if s["id"] == pix["id"])
    assert (pix["options"], pix["reading_prices"], pix["reading_freight"]) == ([10], [35.0], 10.0)
    wrong = client.post("/api/pix/unidades", json={"id": "2026-10-05|saida|MARIA|120.00|1", "unidade": "35"})
    assert wrong.status_code == 422
    assert client.post("/api/pix/unidades", json={"id": pix["id"]}).json() == {"message": "Leitura do Pix apagada."}


def test_pix_with_the_order_value_takes_the_whole_order():
    """Pedido de 330 (10 a 30 + 30 de frete) e um cliente paga 330 dois dias depois: levou as 10."""
    order = service._order(
        service.PixLine(
            "o", date(2026, 10, 13), "saida", "F", "Fornecedor", D("330"), "", None, "fornecedor", "", "", False
        ),
        {},
    )
    sale = service.Sold("s", "Cliente", date(2026, 10, 15), D("330"), [13], "C", aside=True)
    other = service.Sold("x", "Outro", date(2026, 10, 15), D("105"), [3], "O")
    assert service._whole_orders({"s": sale, "x": other}, [order]) == {"s": order}
    assert sale.options == [10]
    order.clients = [sale]
    assert (order.closes, order.for_me) == (True, 0)


def test_your_pick_wins_and_shows_the_gap(batch):
    bruno = "2026-11-05|entrada|BRUNO EXEMPLO LIMA|110.00|1"
    open_ = "2026-11-06|saida|MARIA EXEMPLO SOUZA|580.00|1"
    found = {o.id: o for o in service.orders(batch, {}, {open_: [bruno]})}
    picked = found[open_]
    assert (picked.source, [c.options for c in picked.clients], picked.closes, picked.for_me) == (YOU, [[3]], True, 19)
    assert all(bruno not in [c.id for c in o.candidates] for o in found.values())  # escolhido não é candidato


def test_role_checks():
    service.check_role("entrada", "avulsa")
    with pytest.raises(service.InvalidRoleError, match="Papel inválido"):
        service.check_role("saida", "avulsa")  # avulsa é só para o que entra
    with pytest.raises(service.InvalidRoleError, match="Direção inválida"):
        service.check_role("lado", None)
    assert service.rule_key("FULANO", "280,00") == "FULANO@280.00"
    assert service.rule_key("FULANO", "") == "FULANO"
    with pytest.raises(service.InvalidRoleError, match="Valor inválido"):
        service.rule_key("FULANO", "abc")
    assert service.pix_direction("2026-11-03|saida|FULANO|10.00|1") == "saida"
    with pytest.raises(service.InvalidRoleError, match="Pix inválido"):
        service.pix_direction("qualquer coisa")


def test_api_maps_people_and_single_pix(tmp_path, monkeypatch, moves):
    account = Account(moves, ["2026-10", "2026-11"], date(2026, 11, 30), [])
    monkeypatch.setattr(service, "load_account", lambda _ctx: (SimpleNamespace(problems=[]), account))
    client = make_client(tmp_path)

    body = client.get("/api/pix/resumo").json()
    # pessoas sem papel nem sugestão: o Bruno e a mãe (só os R$ 280 dela têm sugestão)
    assert (len(body["pix"]), body["pending"], body["to_check"], body["people_pending"]) == (12, 2, 4, 2)
    assert [r["value"] for r in body["roles"]["entrada"]] == [
        "cliente",
        "cliente_custo",
        "pessoal",
        "avulsa",
        "fornecedor",
    ]
    assert body["pix"][0]["day"] == "2026-11-22"  # mais recente primeiro
    assert [(o["units"], o["remainder"], o["note"]) for o in body["orders"]] == [(10, 20.0, ""), (3, 15.0, "")]
    order = body["orders"][0]["id"]
    assert client.post("/api/pix/pedido", json={"id": order, "nota": " 1  de 40 "}).json() == {"message": "Anotado."}
    assert client.get("/api/pix/resumo").json()["orders"][0]["note"] == "1 de 40"
    assert client.post("/api/pix/pedido", json={"id": order}).json() == {"message": "Anotação apagada."}
    wrong = client.post("/api/pix/pedido", json={"id": "2026-11-03|entrada|DIEGO|200.00|1", "nota": "x"})
    assert wrong.status_code == 422
    twins = [p["id"] for p in body["pix"] if p["day"] == "2026-11-20"]
    picked = client.post("/api/pix/pedido-clientes", json={"id": order, "pix": twins})
    assert picked.json() == {"message": "Clientes do pedido salvos."}
    first = client.get("/api/pix/resumo").json()["orders"][0]
    assert (first["source"], len(first["clients"]), first["closes"]) == ("você", 2, True)
    other = body["orders"][1]["id"]
    clash = client.post("/api/pix/pedido-clientes", json={"id": other, "pix": twins[:1]})
    assert clash.status_code == 422  # o mesmo Pix em dois pedidos
    wrong = client.post("/api/pix/pedido-clientes", json={"id": order, "pix": [order]})
    assert wrong.status_code == 422  # cliente é Pix que entrou
    back = client.post("/api/pix/pedido-clientes", json={"id": order})
    assert back.json() == {"message": "O pedido voltou para o automático."}


def test_api_client_fixed_price(tmp_path, monkeypatch, moves):
    account = Account(moves, ["2026-10", "2026-11"], date(2026, 11, 30), [])
    monkeypatch.setattr(service, "load_account", lambda _ctx: (SimpleNamespace(problems=[]), account))
    client = make_client(tmp_path)
    price = client.post("/api/pix/preco", json={"chave": "DIEGO EXEMPLO ALVES", "unidade": "35", "frete": "0"})
    assert price.json() == {"message": "Preço do cliente salvo."}
    diego = next(p for p in client.get("/api/pix/resumo").json()["people"] if p["key"] == "DIEGO EXEMPLO ALVES")
    assert (diego["unit_prices"], diego["freight"]) == ([35.0], 0.0)
    several = client.post("/api/pix/preco", json={"chave": "DIEGO EXEMPLO ALVES", "unidade": "35, 25,30"})
    assert several.json() == {"message": "Preço do cliente salvo."}
    diego = next(p for p in client.get("/api/pix/resumo").json()["people"] if p["key"] == "DIEGO EXEMPLO ALVES")
    assert (diego["unit_prices"], diego["freight"]) == ([25.0, 30.0, 35.0], None)
    client.post("/api/pix/preco", json={"chave": "DIEGO EXEMPLO ALVES", "unidade": "35", "frete": "resto"})
    diego = next(p for p in client.get("/api/pix/resumo").json()["people"] if p["key"] == "DIEGO EXEMPLO ALVES")
    assert (diego["unit_prices"], diego["freight"], diego["freight_rest"]) == ([35.0], None, True)
    flags = client.post("/api/pix/cliente", json={"chave": "DIEGO EXEMPLO ALVES", "depois": True, "aparte": True})
    assert flags.json() == {"message": "Cliente atualizado."}
    diego = next(p for p in client.get("/api/pix/resumo").json()["people"] if p["key"] == "DIEGO EXEMPLO ALVES")
    assert (diego["late"], diego["aside"], diego["unit_prices"]) == (True, True, [35.0])  # o preço continua
    client.post("/api/pix/cliente", json={"chave": "DIEGO EXEMPLO ALVES", "aparte": False})
    diego = next(p for p in client.get("/api/pix/resumo").json()["people"] if p["key"] == "DIEGO EXEMPLO ALVES")
    assert (diego["late"], diego["aside"]) == (True, False)
    assert client.post("/api/pix/preco", json={"chave": "X", "unidade": "abc"}).status_code == 422
    assert client.post("/api/pix/preco", json={"chave": "DIEGO EXEMPLO ALVES"}).json() == {
        "message": "Preço fixo apagado."
    }
    body = client.get("/api/pix/resumo").json()
    resale = body["resale"]
    assert (resale["sales"], resale["suppliers"], resale["result"], len(resale["months"])) == (580.0, 420.0, 160.0, 2)
    assert resale["margin_pct"] == pytest.approx(27.59, abs=0.01)
    assert client.post("/api/pix/aceitar-sugestoes").status_code in (404, 405)  # sugestões valem sozinhas

    saved = client.post("/api/pix/papel", json={"direcao": "entrada", "chave": "MAE EXEMPLO SANTOS", "papel": "avulsa"})
    assert saved.json() == {"message": "Papel salvo."}
    friend = "2026-11-03|entrada|DIEGO EXEMPLO ALVES|200.00|1"
    assert client.post("/api/pix/lancamento", json={"id": friend, "papel": "pessoal"}).json() == {
        "message": "Pix marcado."
    }
    assert client.post("/api/pix/lancamento", json={"id": friend, "papel": "avulsa"}).status_code == 200
    bad = client.post("/api/pix/lancamento", json={"id": "2026-11-05|saida|CARLA|50.00|1", "papel": "avulsa"})
    assert bad.status_code == 422  # avulsa não existe para saída
    bad = client.post("/api/pix/papel", json={"direcao": "entrada", "chave": "X", "valor": "abc", "papel": "cliente"})
    assert bad.status_code == 422

    body = client.get("/api/pix/resumo").json()
    marked = next(p for p in body["pix"] if p["id"] == friend)
    assert (marked["role"], marked["source"]) == ("avulsa", "você")
    assert client.post("/api/pix/lancamento", json={"id": friend}).json() == {
        "message": "O Pix voltou para o papel calculado."
    }
    body = client.get("/api/pix/resumo").json()
    assert next(p for p in body["pix"] if p["id"] == friend)["source"] == "conferir"


def test_api_without_statements(tmp_path):
    body = make_client(tmp_path).get("/api/pix/resumo").json()
    assert (body["people"], body["pix"], body["pending"]) == ([], [], 0)
