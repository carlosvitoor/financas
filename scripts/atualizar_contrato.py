"""Regrava contratos/api.json a partir da API atual (rode quando mudar a API de propósito).

O arquivo é o contrato entre o back e as telas: o teste tests/test_contrato_api.py compara a API
com ele, então toda mudança de formato aparece no PR, explícita, para revisão.
"""

from __future__ import annotations

import json
from pathlib import Path

from financas.app import create_app
from financas.settings import Settings

CONTRACT = Path(__file__).resolve().parents[1] / "contratos" / "api.json"


def current_contract() -> dict:
    spec = create_app(Settings(), web_dir=Path("inexistente")).openapi()
    spec.get("info", {}).pop("version", None)  # a versão do pacote muda a cada release; o formato não
    return spec


def render(spec: dict) -> str:
    return json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    CONTRACT.write_text(render(current_contract()), encoding="utf-8")
    print(f"contrato atualizado: {CONTRACT.relative_to(CONTRACT.parents[1])}")
