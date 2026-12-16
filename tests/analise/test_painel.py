"""Painel: o mês contra as suas metas, e as leituras que mais pesam em reais."""

from datetime import date
from decimal import Decimal as D

from conftest import make_client
from financas.analise.conta.api import ACCOUNT, RESALE
from financas.analise.mes.api import ENTRADA, SAIDA, Event
from financas.analise.painel.domain import AccountView, CardView, Goals, Inputs, build

DONE, COMING = "confirmado", "previsto"
HAPPENED = (DONE, "estimado")


def ev(day, direction, label, amount, kind="conta", status=DONE):
    return Event(date.fromisoformat(day), direction, label, D(amount), kind, status)


def name(key):
    return {"2026-12": "dezembro", "2027-01": "janeiro", "2027-02": "fevereiro", "2027-03": "março"}[key]


EVENTS = [
    ev("2026-12-01", SAIDA, "Fatura Itaú", "3000", "fatura"),
    ev("2026-12-02", ENTRADA, "Ana Exemplo", "410"),
    ev("2026-12-02", SAIDA, "Bar", "180"),
    ev("2026-12-07", SAIDA, "Aluguel", "1200", "conta_fixa", "estimado"),
    ev("2026-12-15", ENTRADA, "Adiantamento", "3500", "salario", COMING),
    ev("2026-12-30", ENTRADA, "Folha", "3000", "salario", COMING),
    ev("2026-12-10", SAIDA, "Luz", "300", "conta_fixa", COMING),
]
LOOKUP = {
    (date(2026, 12, 2), ENTRADA, D(410), "Ana Exemplo"): RESALE,
    (date(2026, 12, 2), SAIDA, D(180), "Bar"): ACCOUNT,
}
CARD = CardView(
    personal=D(1400),
    open=True,
    top=("Bares e restaurantes", D(480)),
    endings=[("2027-01", [("Tênis", D(200)), ("Celular", D(210))])],
    subscriptions=[("Spotify", D(25)), ("Academia", D(100))],
)
ACCOUNT_VIEW = AccountView(D(180), None)


NO_GOALS = Goals()


def panel(goals=NO_GOALS):
    inputs = Inputs(
        "2026-12", ["2026-12", "2027-01"], EVENTS, HAPPENED, LOOKUP, goals, date(2026, 12, 8), CARD, ACCOUNT_VIEW
    )
    return build(inputs, name)


def test_month_splits_what_came_in_and_went_out_by_where_it_comes_from():
    p = panel()
    assert (p.came_in, p.went_out, p.coming_in, p.coming_out) == (D(410), D(4380), D(6500), D(300))
    assert p.saved == D(-3970)
    assert p.expected == D(2230)  # o que já aconteceu + o contratado até o fim do mês
    assert [(x.label, x.done, x.coming) for x in p.in_parts] == [("Salário", 0, D(6500)), ("Revenda", D(410), 0)]
    assert [(x.label, x.done, x.coming) for x in p.out_parts] == [
        ("Cartão", D(3000), 0),
        ("Despesas fixas", D(1200), D(300)),
        ("Conta corrente", D(180), 0),
    ]
    assert p.cap_used == D(1580)  # só o variável: cartão pessoal + Conta corrente


def test_goals_come_first_then_the_biggest_in_reais():
    p = panel(Goals(save=D(1500), cap=D(1500)))
    titles = [r.title for r in p.readings]
    assert titles[0] == "Fecha o mês com R$ 2.230,00: R$ 730,00 acima da meta de R$ 1.500,00"
    assert titles[1] == "Passou R$ 80,00 do teto do variável"
    assert "Isso sai direto da sobra." in p.readings[1].detail
    assert titles[2] == "Maior gasto pessoal no cartão: Bares e restaurantes, R$ 480,00"
    assert titles[3] == "Em janeiro acabam as parcelas de Tênis, Celular"
    assert p.readings[3].detail.startswith("A partir de fevereiro, R$ 410,00 por mês voltam para você")
    assert titles[4] == "Negócios deixaram R$ 410,00 no caixa do mês"
    assert len(p.readings) == 5  # as assinaturas (R$ 125) ficam de fora: pesam menos


def test_without_goals_only_the_readings():
    p = panel()
    assert p.readings[0].title.startswith("Maior gasto pessoal no cartão")
    assert p.readings[0].detail == "34% do pessoal no cartão"
    assert any(r.title == "Assinaturas: R$ 1.500,00 por ano" for r in p.readings)


def test_a_month_that_has_not_come_yet_shows_only_what_is_contracted():
    future = [ev("2027-01-15", ENTRADA, "Adiantamento", "3500", "salario", COMING)]
    inputs = Inputs("2027-01", ["2026-12", "2027-01"], future, HAPPENED, {}, Goals(save=D(1000)), date(2026, 12, 8))
    p = build(inputs, name)
    assert p.future
    assert (
        p.readings[0].title == "O contratado para janeiro deixa R$ 3.500,00: R$ 2.500,00 acima da meta de R$ 1.000,00"
    )


def test_painel_api_and_goals(tmp_path):
    client = make_client(tmp_path)
    body = client.get("/api/painel/resumo").json()
    assert body["goal_save"] is None
    saved = client.post("/api/painel/metas", json={"tipo": "sobra", "valor": 1500}).json()
    assert saved["message"] == "Guardar por mês: meta salva."
    assert client.get("/api/painel/resumo").json()["goal_save"] == 1500.0
    assert client.post("/api/painel/metas", json={"tipo": "teto", "valor": -1}).status_code == 422
    assert client.post("/api/painel/metas", json={"tipo": "x", "valor": 1}).status_code == 422
    client.post("/api/painel/metas", json={"tipo": "sobra", "valor": None})
    assert client.get("/api/painel/resumo").json()["goal_save"] is None


def test_readings_follow_the_chosen_month():
    """Cada mês tem as suas leituras: parcelas que acabam nele, o cartão já preso, o 13º; assinatura só no de hoje."""
    card = CardView(
        personal=D(900),
        open=True,
        top=None,
        endings=[("2027-02", [("Tênis", D(200))])],
        subscriptions=[("Spotify", D(25))],
        committed=(D(900), D(1100)),
    )
    events = [
        ev("2027-02-15", ENTRADA, "Adiantamento", "3500", "salario", COMING),
        ev("2027-02-28", ENTRADA, "Hora extra", "450", "banco_horas", COMING),
    ]
    inputs = Inputs(
        "2027-02", ["2026-12", "2027-01", "2027-02"], events, HAPPENED, {}, NO_GOALS, date(2026, 12, 8), card
    )
    titles = [r.title for r in build(inputs, name).readings]
    assert titles == [
        "Cartão de fevereiro já tem R$ 900,00 presos",
        "Banco de horas: R$ 450,00 este mês",
        "Este mês acabam as parcelas de Tênis",
    ]
    assert not any("Assinaturas" in t for t in titles)  # fato fixo: só aparece no mês de hoje
