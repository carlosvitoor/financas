"""O assunto Gastos roda sozinho: só as telas e rotas dele, sem nenhum outro assunto."""

import json

import pytest
from fastapi.testclient import TestClient

from financas.app import create_app
from financas.gastos import __main__ as entry
from financas.gastos.api import SPECS
from financas.settings import Settings

GASTOS = [
    "beneficios",
    "cartoes",
    "categorias",
    "economizar",
    "fixas",
    "gastos",
]  # Conta corrente é tela da análise (separa o que é de outras telas)


@pytest.fixture
def client(tmp_path):
    cartoes, conta = tmp_path / "cartoes", tmp_path / "conta"
    cartoes.mkdir()
    conta.mkdir()
    config = tmp_path / "settings.json"
    config.write_text(
        json.dumps(
            {
                "sources": {"cartoes": str(cartoes), "conta": str(conta), "processed": str(tmp_path / "processado")},
                "open_browser": False,
            }
        )
    )
    return TestClient(create_app(Settings.load(config), modules=SPECS))


def test_menu_lists_only_gastos_screens(client):
    assert sorted(m["id"] for m in client.get("/api/modules").json()) == GASTOS


def test_gastos_screens_work_and_other_subjects_are_absent(client):
    for screen in GASTOS:
        assert client.get(f"/api/{screen}/resumo").status_code == 200, screen
    for other in (
        "/api/salario/resumo",
        "/api/banco-horas/resumo",
        "/api/mercado-livre/resumo",
        "/api/mes/resumo",
        "/api/conta/resumo",
    ):
        assert client.get(other).status_code == 404, other


def test_command_line_serves_only_gastos(tmp_path, monkeypatch):
    """python -m financas.gastos sobe o app só com as telas de Gastos, na porta pedida."""
    served = {}
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **options: served.update(app=app, **options))
    config = tmp_path / "settings.json"
    config.write_text(json.dumps({"open_browser": False}))
    monkeypatch.setattr("sys.argv", ["financas.gastos", "--config", str(config), "--porta", "9124"])
    entry.main()
    assert served["port"] == 9124
    assert sorted(m.id for m in served["app"].state.modules) == GASTOS
