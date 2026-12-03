"""Mapear Pix sobre uma conta sintética: quem é cada pessoa e o papel de cada Pix (venda só com fornecedor perto)."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from conftest import make_client
from financas.analise.pix import service
from financas.analise.pix.service import AUTO, CHECK, PIX, YOU, RoleStore, accept_suggestions, build_map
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
    """Sugestões aceitas + a mãe marcada como avulsa (os R$ 280 dela ficam pessoal pela regra por valor)."""
    store = RoleStore(tmp_path)
    store.save_many(accept_suggestions(build_map(moves, store.load())))
    store.save_many([("entrada", "MAE EXEMPLO SANTOS", "avulsa"), ("saida", "CARLA EXEMPLO NUNES", "pessoal")])
    return store


def by_day(pix_map):
    return [(p.day.isoformat(), p.name, p.value, p.role, p.source) for p in sorted(pix_map.pix, key=lambda p: p.day)]


@pytest.mark.parametrize(
    ("value", "expected"),
    [("360", True), ("110", True), ("85", True), ("175", True), ("101", False), ("12", False), ("10", False)],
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
    # nada marcado ainda: nenhum Pix tem papel, nem os de cliente (sem fornecedor marcado não há venda)
    assert pix_map.pending == 12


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
    assert (len(body["pix"]), body["pending"], body["people_pending"], body["suggestions"]) == (12, 12, 5, 4)
    assert [r["value"] for r in body["roles"]["entrada"]] == ["cliente", "pessoal", "avulsa", "fornecedor"]
    assert body["pix"][0]["day"] == "2026-11-22"  # mais recente primeiro

    assert client.post("/api/pix/aceitar-sugestoes").json() == {"message": "4 sugestão(ões) aceita(s)."}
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
