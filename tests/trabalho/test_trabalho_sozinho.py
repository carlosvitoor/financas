"""O assunto Trabalho roda sozinho: só as telas e rotas dele, sem nenhum outro assunto."""

import json
from datetime import date

from fastapi.testclient import TestClient

from conftest import workdays, write_timesheet
from financas.app import create_app
from financas.settings import Settings
from financas.trabalho import __main__ as entry
from financas.trabalho.api import SPECS


def make_trabalho_client(tmp_path):
    ponto, holerites = tmp_path / "ponto", tmp_path / "holerites"
    ponto.mkdir()
    holerites.mkdir()
    rows = {d: ["09:00", "12:00", "13:00", "19:00"] for d in workdays(date(2026, 10, 12), 10)}
    write_timesheet(ponto / "ponto.xlsx", rows)
    config = tmp_path / "settings.json"
    config.write_text(
        json.dumps(
            {
                "sources": {
                    "timesheets": str(ponto),
                    "payslips": str(holerites),
                    "processed": str(tmp_path / "processado"),
                },
                "payroll": {"salary": "8500", "dsr_pct": "20", "ir_pct": "27.5"},
                "open_browser": False,
            }
        )
    )
    return TestClient(create_app(Settings.load(config), modules=SPECS))


def test_menu_lists_only_trabalho_screens(tmp_path):
    client = make_trabalho_client(tmp_path)
    assert [m["id"] for m in client.get("/api/modules").json()] == [
        "salario",
        "banco-horas",
        "ferias",
        "rescisao",
        "fgts",
    ]


def test_trabalho_screens_work_and_other_subjects_are_absent(tmp_path):
    client = make_trabalho_client(tmp_path)
    assert client.get("/api/banco-horas/resumo").status_code == 200
    for other in ("/api/cartoes/resumo", "/api/conta/resumo", "/api/mercado-livre/resumo", "/api/mes/resumo"):
        assert client.get(other).status_code == 404, other


def test_command_line_serves_only_trabalho(tmp_path, monkeypatch):
    """python -m financas.trabalho sobe o app só com as telas de Trabalho, na porta pedida."""
    served = {}
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **options: served.update(app=app, **options))
    config = tmp_path / "settings.json"
    config.write_text(json.dumps({"open_browser": False}))
    monkeypatch.setattr("sys.argv", ["financas.trabalho", "--config", str(config), "--porta", "9123"])
    entry.main()
    assert served["port"] == 9123
    assert [m.id for m in served["app"].state.modules] == ["salario", "banco-horas", "ferias", "rescisao", "fgts"]
