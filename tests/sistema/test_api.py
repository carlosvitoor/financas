from datetime import date

import pytest
from fastapi.testclient import TestClient

from conftest import make_client, workdays
from financas.app import create_app
from financas.settings import Settings


def test_modules_and_sources(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/api/modules").json() == [
        {
            "id": "mes",
            "title": "Mês a mês",
            "group": "Início",
            "page": "/telas/analise/mes/page.js",
            "menu": True,
        },
        {
            "id": "inicio",
            "title": "O que fazer com o dinheiro",
            "group": "Início",
            "page": "/telas/analise/inicio/page.js",
            "menu": True,
        },
        {"id": "gastos", "title": "Mês", "group": "Gastos", "page": "/telas/gastos/gastos/page.js", "menu": True},
        {"id": "cartoes", "title": "Cartões", "group": "Gastos", "page": "/telas/gastos/cartoes/page.js", "menu": True},
        {
            "id": "conta",
            "title": "Conta corrente",
            "group": "Gastos",
            "page": "/telas/analise/conta/page.js",
            "menu": True,
        },
        {
            "id": "economizar",
            "title": "Onde economizar",
            "group": "Gastos",
            "page": "/telas/gastos/economizar/page.js",
            "menu": True,
        },
        {
            "id": "categorias",
            "title": "Classificar",
            "group": "Gastos",
            "page": "/telas/gastos/categorias/page.js",
            "menu": True,
        },
        {
            "id": "fixas",
            "title": "Fixas e assinaturas",
            "group": "Contas e assinaturas",
            "page": "/telas/gastos/fixas/page.js",
            "menu": True,
        },
        {
            "id": "beneficios",
            "title": "Cartão de benefícios",
            "group": "Contas e assinaturas",
            "page": "/telas/gastos/beneficios/page.js",
            "menu": True,
        },
        {
            "id": "apartamento",
            "title": "Apartamento",
            "group": "Meta do imóvel",
            "page": "/telas/analise/apartamento/page.js",
            "menu": True,
        },
        {
            "id": "financiamento",
            "title": "Financiamento",
            "group": "Meta do imóvel",
            "page": "/telas/analise/financiamento/page.js",
            "menu": True,
        },
        {
            "id": "plano",
            "title": "Plano",
            "group": "Meta do imóvel",
            "page": "/telas/analise/plano/page.js",
            "menu": True,
        },
        {
            "id": "patrimonio",
            "title": "Cofrinho e caixa",
            "group": "Meta do imóvel",
            "page": "/telas/analise/patrimonio/page.js",
            "menu": True,
        },
        {
            "id": "fgts",
            "title": "FGTS",
            "group": "Meta do imóvel",
            "page": "/telas/trabalho/fgts/page.js",
            "menu": True,
        },
        {
            "id": "salario",
            "title": "Salário",
            "group": "Trabalho e negócios",
            "page": "/telas/trabalho/salario/page.js",
            "menu": True,
        },
        {
            "id": "banco-horas",
            "title": "Banco de horas",
            "group": "Trabalho e negócios",
            "page": "/telas/trabalho/banco-horas/page.js",
            "menu": True,
        },
        {
            "id": "ferias",
            "title": "Férias",
            "group": "Trabalho e negócios",
            "page": "/telas/trabalho/ferias/page.js",
            "menu": True,
        },
        {
            "id": "rescisao",
            "title": "Rescisão",
            "group": "Trabalho e negócios",
            "page": "/telas/trabalho/rescisao/page.js",
            "menu": True,
        },
        {
            "id": "mercado-livre",
            "title": "Mercado Livre",
            "group": "Trabalho e negócios",
            "page": "/telas/mercado_livre/mercado-livre/page.js",
            "menu": True,
        },
        {
            "id": "revenda",
            "title": "Revenda",
            "group": "Trabalho e negócios",
            "page": "/telas/revenda/revenda/page.js",
            "menu": True,
        },
        {"id": "painel", "title": "Painel", "group": "Início", "page": "/telas/analise/painel/page.js", "menu": False},
    ]
    names = {s["name"]: s for s in client.get("/api/sources").json()}
    assert names["timesheets"]["files"] == 1
    assert names["payslips"]["available"]


def test_summary_computes_from_timesheet(tmp_path):
    body = make_client(tmp_path).get("/api/banco-horas/resumo").json()
    assert body["as_of"] == workdays(date(2026, 10, 12), 30)[-1].isoformat()
    first = body["periods"][0]
    assert first["status"] == "closed"
    assert first["applied_minutes"] > 0
    assert body["profile"]["net_pct"] == 72.5
    assert body["payments"][-1]["bank_paid_minutes"] == body["closing"]["minutes"]


def test_summary_without_projection_uses_only_punched_hours(tmp_path):
    body = make_client(tmp_path).get("/api/banco-horas/resumo").json()
    assert body["projection"] is False
    assert all(p["projected_minutes"] == 0 for p in body["periods"])
    assert body["closing"]["minutes"] == body["balance_now"]["minutes"] > 0
    assert body["closing"]["gross"] == body["balance_now"]["gross"]


def test_summary_with_projection_adds_future_days(tmp_path):
    body = make_client(tmp_path, projection=True).get("/api/banco-horas/resumo").json()
    assert body["projection"] is True
    assert body["closing"]["gross"] > body["balance_now"]["gross"] >= 0


def test_missing_folder_returns_503(tmp_path):
    client = make_client(tmp_path, with_data=False, create_folders=False)
    response = client.get("/api/banco-horas/resumo")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "source_unavailable"


def test_empty_folder_returns_422(tmp_path):
    response = make_client(tmp_path, with_data=False).get("/api/banco-horas/resumo")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "missing_data"


def test_ingestion_endpoint(tmp_path):
    body = make_client(tmp_path).get("/api/banco-horas/ingestao").json()
    assert body["files"][0]["name"].startswith("ponto_2026-10-12_a_")
    assert body["files"][0]["in_use"] > 0
    assert {c["status"] for c in body["cycles"]} <= {"open", "closed"}


def test_days_endpoint(tmp_path):
    days = make_client(tmp_path).get("/api/banco-horas/dias").json()
    assert days
    assert days[0]["kind"] in {"workday", "saturday", "sunday", "holiday"}


@pytest.mark.skipif("FINANCAS_REAL_DATA" not in __import__("os").environ, reason="usa dados pessoais locais")
def test_real_data_matches_validated_numbers():
    import os
    from pathlib import Path

    client = TestClient(create_app(Settings.load(Path(os.environ["FINANCAS_REAL_DATA"]))))
    body = client.get("/api/banco-horas/resumo").json()
    assert body["balance_now"]["minutes"] == 3171
