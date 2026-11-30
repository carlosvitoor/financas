import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from conftest import workdays, write_timesheet
from financas.app import create_app
from financas.settings import Settings


def make_client(tmp_path, with_data=True, create_folders=True, projection=False):
    ponto, holerites = tmp_path / "ponto", tmp_path / "holerites"
    if create_folders:
        ponto.mkdir()
        holerites.mkdir()
    if with_data:
        rows = {d: ["09:00", "12:00", "13:00", "19:00"] for d in workdays(date(2026, 10, 12), 30)}  # 9h por dia útil
        write_timesheet(ponto / "ponto.xlsx", rows)
    config = tmp_path / "settings.json"
    config.write_text(
        json.dumps(
            {
                "sources": {
                    "timesheets": str(ponto),
                    "payslips": str(holerites),
                    "processed": str(tmp_path / "processado"),
                    "mercado_livre": str(tmp_path / "mercado-livre"),
                    "cartoes": str(tmp_path / "cartoes"),
                    "conta": str(tmp_path / "conta"),
                },
                "payroll": {"salary": "9200", "dsr_pct": "20", "ir_pct": "27.5"},
                "open_browser": False,
                "banco_horas": {"projection": projection},
            }
        )
    )
    return TestClient(create_app(Settings.load(config)))


def test_modules_and_sources(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/api/modules").json() == [
        {"id": "fluxo", "title": "Entradas x Saídas", "group": "Visão geral"},
        {"id": "explorar", "title": "Monte sua visão", "group": "Visão geral"},
        {"id": "extrato", "title": "Extrato explicado", "group": "Visão geral"},
        {"id": "economia", "title": "Onde economizar", "group": "Visão geral"},
        {"id": "categorias", "title": "Categorias", "group": "Visão geral"},
        {"id": "entradas", "title": "Resumo mensal", "group": "Entradas"},
        {"id": "salario", "title": "Salário", "group": "Entradas"},
        {"id": "banco-horas", "title": "Banco de horas", "group": "Entradas"},
        {"id": "mercado-livre", "title": "Mercado Livre", "group": "Entradas"},
        {"id": "negocios", "title": "Negócios", "group": "Entradas"},
        {"id": "cartoes", "title": "Cartões", "group": "Saídas"},
        {"id": "conta", "title": "Conta corrente", "group": "Saídas"},
        {"id": "fixas", "title": "Despesas fixas", "group": "Saídas"},
        {"id": "patrimonio", "title": "Visão do patrimônio", "group": "Patrimônio"},
        {"id": "fgts", "title": "FGTS", "group": "Patrimônio"},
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
