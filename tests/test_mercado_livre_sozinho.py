"""O assunto Mercado Livre roda sozinho: só a tela e as rotas dele, sem nenhum outro assunto."""

import json

import pytest
from fastapi.testclient import TestClient

from financas.app import create_app
from financas.mercado_livre import __main__ as entry
from financas.mercado_livre.api import SPECS
from financas.settings import Settings


@pytest.fixture
def client(tmp_path):
    vendas = tmp_path / "mercado-livre"
    vendas.mkdir()
    config = tmp_path / "settings.json"
    config.write_text(
        json.dumps(
            {
                "sources": {"mercado_livre": str(vendas), "processed": str(tmp_path / "processado")},
                "open_browser": False,
            }
        )
    )
    return TestClient(create_app(Settings.load(config), modules=SPECS))


def test_menu_lists_only_mercado_livre(client):
    assert [m["id"] for m in client.get("/api/modules").json()] == ["mercado-livre"]


def test_mercado_livre_works_and_other_subjects_are_absent(client):
    assert client.get("/api/mercado-livre/resumo").status_code == 200
    for other in ("/api/salario/resumo", "/api/conta/resumo", "/api/negocios/resumo", "/api/fluxo/resumo"):
        assert client.get(other).status_code == 404, other


def test_command_line_serves_only_mercado_livre(tmp_path, monkeypatch):
    """python -m financas.mercado_livre sobe o app só com a tela do Mercado Livre, na porta pedida."""
    served = {}
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **options: served.update(app=app, **options))
    config = tmp_path / "settings.json"
    config.write_text(json.dumps({"open_browser": False}))
    monkeypatch.setattr("sys.argv", ["financas.mercado_livre", "--config", str(config), "--porta", "9125"])
    entry.main()
    assert served["port"] == 9125
    assert [m.id for m in served["app"].state.modules] == ["mercado-livre"]
