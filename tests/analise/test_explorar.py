from datetime import date
from decimal import Decimal as D

import pytest

from conftest import make_client
from financas.analise.explorar.domain import (
    Dimension,
    Filter,
    Measure,
    Query,
    QueryError,
    bucket_key,
    describe_fields,
    run,
)
from financas.analise.fluxo.presenter import present_flow
from financas.analise.fluxo.service import FluxoService
from financas.core.datasets import BOOL, DATE, HOURS, MONEY, MONTH, TEXT, Dataset, Field
from financas.core.flows import ENTRADA, SAIDA, FlowItem, FlowResult, FlowSource

TODAY = date(2026, 11, 30)


def sample() -> Dataset:
    fields = [
        Field("data", "Dia", DATE),
        Field("mes", "Mês", MONTH),
        Field("tipo", "Tipo", TEXT),
        Field("pago", "Pago", BOOL),
        Field("horas", "Horas", HOURS),
        Field("valor", "Valor", MONEY),
    ]
    rows = [
        {"data": date(2026, 11, 2), "mes": "2026-11", "tipo": "A", "pago": True, "horas": D(8), "valor": D(400)},
        {"data": date(2026, 11, 3), "mes": "2026-11", "tipo": "B", "pago": False, "horas": D(10), "valor": D(600)},
        {"data": date(2026, 11, 9), "mes": "2026-11", "tipo": "A", "pago": True, "horas": D(6), "valor": None},
        {"data": date(2026, 10, 5), "mes": "2026-10", "tipo": "A", "pago": True, "horas": D(4), "valor": D(100)},
    ]
    return Dataset(fields, rows)


def test_buckets():
    day = date(2026, 11, 26)  # quinta
    assert bucket_key(day, DATE, "week") == "2026-11-23"
    assert bucket_key(day, DATE, "weekday") == "3"
    assert bucket_key(day, DATE, "quarter") == "2026-T4"
    assert bucket_key("2026-02", MONTH, "year") == "2026"
    assert bucket_key(True, BOOL, None) == "Sim"
    assert bucket_key(None, TEXT, None) == ""


def test_group_split_and_totals():
    r = run(
        sample(),
        Query((Measure("sum", "horas"), Measure("count")), Dimension("data", "month"), Dimension("tipo")),
        TODAY,
    )
    assert r.groups == ["2026-10", "2026-11"]
    assert r.splits == ["A", "B"]
    assert r.cells[("2026-11", "A")] == [14.0, 2.0]
    assert r.cells[("2026-11", "B")] == [10.0, 1.0]
    assert ("2026-10", "B") not in r.cells
    assert r.group_totals["2026-11"] == [24.0, 3.0]
    assert r.split_totals == {"A": [18.0, 3.0], "B": [10.0, 1.0]}
    assert r.total == [28.0, 4.0]


def test_ratio_uses_only_rows_with_both_sides():
    """Linha com horas mas sem valor (mês sem holerite) não dilui a razão."""
    r = run(sample(), Query((Measure("ratio", "valor", "horas"),), Dimension("mes")), TODAY)
    assert r.group_totals["2026-11"] == [round(1000 / 18, 4)]
    assert r.total == [round(1100 / 22, 4)]
    assert r.measures[0].kind == "money_per_hour"


def test_filters_sort_limit_and_share():
    data = sample()
    r = run(data, Query((Measure("sum", "horas"),), Dimension("tipo"), filters=(Filter("pago", "in", ["Sim"]),)), TODAY)
    assert r.groups == ["A"]
    assert r.total == [18.0]
    r = run(
        data,
        Query((Measure("sum", "horas"),), Dimension("data", "day"), filters=(Filter("data", "last_days", 28),)),
        TODAY,
    )
    assert r.groups == ["2026-11-03", "2026-11-09"]
    r = run(data, Query((Measure("sum", "horas"),), Dimension("data", "day"), sort="desc", limit=2), TODAY)
    assert r.groups == ["2026-11-03", "2026-11-02"]
    assert r.hidden_groups == 2
    r = run(data, Query((Measure("share", "valor"),), Dimension("tipo")), TODAY)
    assert r.group_totals["B"] == [round(600 / 1100 * 100, 4)]
    r = run(
        data,
        Query((Measure("avg", "horas"),), filters=(Filter("horas", "gte", "6"), Filter("tipo", "contains", "a"))),
        TODAY,
    )
    assert r.total == [7.0]  # só tipo A (sem diferenciar maiúscula) com 6h ou mais: 8h e 6h


def test_bad_questions_are_explained():
    with pytest.raises(QueryError, match="não é um número"):
        run(sample(), Query((Measure("sum", "tipo"),)), TODAY)
    with pytest.raises(QueryError, match="Campo desconhecido"):
        run(sample(), Query((Measure("count"),), Dimension("nada")), TODAY)
    with pytest.raises(QueryError, match="não agrupa"):
        run(sample(), Query((Measure("count"),), Dimension("mes", "week")), TODAY)


def test_field_description_for_filters():
    infos = {i.field.id: i for i in describe_fields(sample())}
    assert infos["tipo"].values == ["A", "B"]
    assert (infos["data"].first, infos["data"].last) == ("2026-10-05", "2026-11-09")


def test_flow_dataset_matches_flow_screen_totals():
    """O que a exploração soma é o mesmo que a tela Entradas x Saídas mostra, inclusive com extrato cobrindo cartão."""

    def collect(year):
        return FlowResult(
            sources=[
                FlowSource("conta", "Conta", SAIDA, "#/conta"),
                FlowSource("cartao", "Cartão", SAIDA, "#/cartoes"),
                FlowSource("salario", "Salário", ENTRADA, "#/salario"),
            ],
            items=[
                FlowItem("2026-01", "conta", "fatura", "Fatura paga", D("900"), cash=True, covers="cartao"),
                FlowItem("2026-01", "cartao", "mercado", "Mercado", D("850")),  # conferência: não soma
                FlowItem("2026-02", "cartao", "mercado", "Mercado", D("300")),  # mês sem extrato: soma
                FlowItem("2026-01", "salario", "salario", "Salário", D("5000")),
            ],
            years={2026},
            cash_months={"2026-01"},
        )

    service = FluxoService(collect, TODAY)
    _, items = service.counted(2026)
    screen = present_flow(service.report(2026))
    for month in screen.months:
        out = sum(i.amount for i, s in items if i.month == month.month and s.direction == SAIDA)
        assert float(out) == month.saidas
    assert sum(i.amount for i, _ in items) == D("6200")


def test_api_sources_query_and_saved_views(tmp_path):
    client = make_client(tmp_path)
    ids = [s["id"] for s in client.get("/api/explorar/fontes").json()]
    assert {"ponto", "ganho-hora", "holerites", "cartoes", "conta", "fluxo"} <= set(ids)

    info = client.get("/api/explorar/fontes/ponto").json()
    assert info["rows"] > 0
    assert any(f["id"] == "trabalhadas" for f in info["fields"])

    body = {
        "dataset": "ponto",
        "query": {
            "measures": [{"agg": "sum", "field": "trabalhadas"}, {"agg": "sum", "field": "banco"}],
            "group": {"field": "data", "bucket": "weekday"},
        },
    }
    out = client.post("/api/explorar/consulta", json=body).json()
    assert out["groups"] == ["0", "1", "2", "3", "4"]  # 9h por dia útil, nada no fim de semana
    assert out["total"] == [
        270.0,
        64.8,
    ]  # 30 dias × 9h; +1h por dia útil e 9h × 1,4 nos 3 feriados (12/10, 02/11, 20/11)
    assert out["measures"][0]["kind"] == "hours"

    bad = client.post(
        "/api/explorar/consulta", json={"dataset": "ponto", "query": {"measures": [{"agg": "sum", "field": "tipo"}]}}
    )
    assert bad.status_code == 422
    assert "não é um número" in bad.json()["error"]["message"]
    assert client.get("/api/explorar/fontes/nada").status_code == 404

    lines = client.post(
        "/api/explorar/linhas",
        json={"dataset": "ponto", "filters": [{"field": "data", "op": "gte", "value": "2026-11-20"}]},
    ).json()
    assert lines["total"] == len(lines["rows"])
    assert all(r["data"] >= "2026-11-20" for r in lines["rows"])

    views = client.get("/api/explorar/visoes").json()
    assert views["saved"] == []
    assert any(v["id"] == "sug-ganho-hora" for v in views["suggestions"])
    suggestion = next(v for v in views["suggestions"] if v["id"] == "sug-horas-semana")
    saved = client.post("/api/explorar/visoes", json={**suggestion, "name": "Minhas horas"}).json()
    assert saved["id"] != suggestion["id"]
    assert saved["suggested"] is False
    again = client.post("/api/explorar/visoes", json={**saved, "chart": "lines"}).json()
    assert again["id"] == saved["id"]
    assert [v["chart"] for v in client.get("/api/explorar/visoes").json()["saved"]] == ["lines"]
    assert client.delete(f"/api/explorar/visoes/{saved['id']}").status_code == 200
    assert client.delete(f"/api/explorar/visoes/{saved['id']}").status_code == 404


def test_every_suggestion_runs(tmp_path):
    """As visões prontas não podem quebrar: cada uma roda na fonte dela (vazia ou não)."""
    client = make_client(tmp_path)
    for view in client.get("/api/explorar/visoes").json()["suggestions"]:
        response = client.post("/api/explorar/consulta", json={"dataset": view["dataset"], "query": view["query"]})
        assert response.status_code in (200, 422, 503), view["id"]
        if response.status_code != 200:
            assert response.json()["error"]["code"] != "invalid_query", view["id"]
