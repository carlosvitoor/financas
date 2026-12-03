"""Mapear Pix sobre uma conta sintética: papel por pessoa, exceção por valor e os palpites da Conta corrente."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from conftest import make_client
from financas.analise.pix import service
from financas.analise.pix.service import RoleStore, accept_suggestions, build_map
from financas.gastos.conta.analysis import Account
from financas.gastos.conta.classify import classify
from financas.gastos.conta.models import Entry

HOLDER = "JOAO EXEMPLO DA SILVA"
RULES = {
    "entrada": {"DIEGO EXEMPLO ALVES": "Compradores", "MAE EXEMPLO SANTOS@280.00": "Ajuda da família"},
    "saida": {"MARIA EXEMPLO SOUZA": "Fornecedores"},
}


def e(day, kind, description, amount):
    return Entry(date.fromisoformat(day), kind, description, D(amount))


ENTRIES = [
    e("2026-10-01", "PIX RECEBIDO", "MAE EXEMPLO SANTOS", "280.00"),  # ajuda fixa (regra por valor)
    e("2026-10-02", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "300.00"),  # comprador
    e("2026-10-05", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-120.00"),  # fornecedor
    e("2026-10-08", "PIX ENVIADO", HOLDER, "-100.00"),  # ida e volta entre contas suas: fica de fora
    e("2026-10-09", "PIX RECEBIDO", HOLDER, "100.00"),
    e("2026-10-20", "PIX RECEBIDO", "BRUNO EXEMPLO LIMA", "80.00"),  # ninguém sabe ainda
    e("2026-11-01", "PIX RECEBIDO", "MAE EXEMPLO SANTOS", "280.00"),
    e("2026-11-03", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "200.00"),
    e("2026-11-05", "PIX ENVIADO", "CARLA EXEMPLO NUNES", "-50.00"),  # Pix para pessoa
    e("2026-11-09", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1000.00"),  # empresa por QR: fica de fora
    e("2026-11-15", "PIX RECEBIDO", "MAE EXEMPLO SANTOS", "150.00"),  # outro valor da mãe: avulsa
]


@pytest.fixture
def moves():
    return classify(sorted(ENTRIES, key=lambda x: x.day), RULES, HOLDER)


def people(pix_map):
    return {(p.direction, p.name): p for p in pix_map.people}


def test_map_lists_each_person_with_the_guess_from_the_account(moves):
    pix_map = build_map(moves, {"entrada": {}, "saida": {}})
    found = people(pix_map)
    assert set(found) == {
        ("entrada", "Mae Exemplo Santos"),
        ("entrada", "Diego Exemplo Alves"),
        ("entrada", "Bruno Exemplo Lima"),
        ("saida", "Maria Exemplo Souza"),
        ("saida", "Carla Exemplo Nunes"),
    }
    assert (pix_map.pix, pix_map.pending) == (8, 8)
    assert found[("entrada", "Diego Exemplo Alves")].suggestion == "cliente"
    assert found[("saida", "Maria Exemplo Souza")].suggestion == "fornecedor"
    assert found[("saida", "Carla Exemplo Nunes")].suggestion == "pessoal"
    assert found[("entrada", "Bruno Exemplo Lima")].suggestion is None
    mom = found[("entrada", "Mae Exemplo Santos")]
    assert (mom.count, mom.total, mom.suggestion) == (3, D("710.00"), None)
    # só os R$ 280 têm palpite (a ajuda); o outro valor fica para você decidir
    assert [(a.value, a.count, a.suggestion) for a in mom.amounts] == [
        (D("280.00"), 2, "pessoal"),
        (D("150.00"), 1, None),
    ]
    assert pix_map.people[0].pending  # o que falta mapear vem primeiro


def test_role_by_amount_beats_the_role_of_the_person(moves, tmp_path):
    store = RoleStore(tmp_path)
    store.save_many(accept_suggestions(build_map(moves, store.load())))
    store.save_many([("entrada", "MAE EXEMPLO SANTOS", "avulsa"), ("entrada", "BRUNO EXEMPLO LIMA", "cliente")])
    assert store.load()["entrada"]["MAE EXEMPLO SANTOS@280.00"] == "pessoal"

    pix_map = build_map(moves, store.load())
    assert pix_map.pending == 0
    mom = people(pix_map)[("entrada", "Mae Exemplo Santos")]
    assert (mom.role, [(a.value, a.role) for a in mom.amounts]) == (
        "avulsa",
        [(D("280.00"), "pessoal"), (D("150.00"), None)],
    )
    assert pix_map.totals == {
        "entrada": {"pessoal": D("560.00"), "avulsa": D("150.00"), "cliente": D("580.00")},
        "saida": {"fornecedor": D("120.00"), "pessoal": D("50.00")},
    }
    assert accept_suggestions(pix_map) == []

    store.save_many([("entrada", "BRUNO EXEMPLO LIMA", None)])  # apagar a regra
    assert "BRUNO EXEMPLO LIMA" not in store.load()["entrada"]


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


def test_api_maps_and_accepts_suggestions(tmp_path, monkeypatch, moves):
    account = Account(moves, ["2026-10", "2026-11"], date(2026, 11, 30), [])
    monkeypatch.setattr(service, "load_account", lambda _ctx: (SimpleNamespace(problems=[]), account))
    client = make_client(tmp_path)

    body = client.get("/api/pix/resumo").json()
    assert (body["pix"], body["pending"], body["suggestions"]) == (8, 8, 4)
    assert [r["value"] for r in body["roles"]["entrada"]] == ["cliente", "pessoal", "avulsa", "fornecedor"]

    assert client.post("/api/pix/aceitar-sugestoes").json() == {"message": "4 sugestão(ões) aceita(s)."}
    saved = client.post("/api/pix/papel", json={"direcao": "entrada", "chave": "MAE EXEMPLO SANTOS", "papel": "avulsa"})
    assert saved.json() == {"message": "Papel salvo."}
    bad = client.post("/api/pix/papel", json={"direcao": "saida", "chave": "X", "papel": "avulsa"})
    assert bad.status_code == 422
    bad = client.post("/api/pix/papel", json={"direcao": "entrada", "chave": "X", "valor": "abc", "papel": "cliente"})
    assert bad.status_code == 422

    body = client.get("/api/pix/resumo").json()
    assert (body["pending"], body["suggestions"]) == (1, 0)  # só o Bruno falta
    bruno = next(p for p in body["people"] if p["name"] == "Bruno Exemplo Lima")
    assert (bruno["pending"], bruno["role"], bruno["amounts"]) == (
        1,
        None,
        [{"value": 80.0, "count": 1, "role": None, "suggestion": None}],
    )
    removed = client.post(
        "/api/pix/papel", json={"direcao": "entrada", "chave": "MAE EXEMPLO SANTOS", "valor": "280", "papel": None}
    )
    assert removed.json() == {"message": "Regra apagada."}


def test_api_without_statements(tmp_path):
    body = make_client(tmp_path).get("/api/pix/resumo").json()
    assert (body["people"], body["pix"], body["pending"]) == ([], 0, 0)
