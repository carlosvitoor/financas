from datetime import date

import pytest
from fastapi.testclient import TestClient

from conftest import make_client, workdays
from financas.app import create_app
from financas.settings import Settings


def test_modules_and_sources(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/api/modules").json() == [
        {"id": "mes", "title": "Mês atual", "group": "Visão geral", "page": "/telas/analise/mes/page.js"},
        {
            "id": "proximos",
            "title": "Próximos meses",
            "group": "Visão geral",
            "page": "/telas/analise/proximos/page.js",
        },
        {"id": "fluxo", "title": "Entradas x Saídas", "group": "Visão geral", "page": "/telas/analise/fluxo/page.js"},
        {
            "id": "explorar",
            "title": "Monte sua visão",
            "group": "Visão geral",
            "page": "/telas/analise/explorar/page.js",
        },
        {
            "id": "extrato",
            "title": "Extrato explicado",
            "group": "Visão geral",
            "page": "/telas/analise/extrato/page.js",
        },
        {
            "id": "economia",
            "title": "Onde economizar",
            "group": "Visão geral",
            "page": "/telas/analise/economia/page.js",
        },
        {"id": "categorias", "title": "Categorias", "group": "Visão geral", "page": "/telas/gastos/categorias/page.js"},
        {"id": "entradas", "title": "Resumo mensal", "group": "Entradas", "page": "/telas/analise/entradas/page.js"},
        {"id": "salario", "title": "Salário", "group": "Entradas", "page": "/telas/trabalho/salario/page.js"},
        {
            "id": "banco-horas",
            "title": "Banco de horas",
            "group": "Entradas",
            "page": "/telas/trabalho/banco-horas/page.js",
        },
        {
            "id": "mercado-livre",
            "title": "Mercado Livre",
            "group": "Entradas",
            "page": "/telas/mercado_livre/mercado-livre/page.js",
        },
        {"id": "revenda", "title": "Revenda", "group": "Entradas", "page": "/telas/revenda/revenda/page.js"},
        {"id": "negocios", "title": "Negócios", "group": "Entradas", "page": "/telas/analise/negocios/page.js"},
        {"id": "cartoes", "title": "Cartões", "group": "Saídas", "page": "/telas/gastos/cartoes/page.js"},
        {"id": "conta", "title": "Conta corrente", "group": "Saídas", "page": "/telas/gastos/conta/page.js"},
        {"id": "fixas", "title": "Despesas fixas", "group": "Saídas", "page": "/telas/gastos/fixas/page.js"},
        {
            "id": "patrimonio",
            "title": "Visão do patrimônio",
            "group": "Patrimônio",
            "page": "/telas/analise/patrimonio/page.js",
        },
        {"id": "fgts", "title": "FGTS", "group": "Patrimônio", "page": "/telas/trabalho/fgts/page.js"},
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
