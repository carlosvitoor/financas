"""Regrava contratos/api.json a partir da API atual (rode quando mudar a API de propósito).

O arquivo é o contrato entre o back e as telas: o teste tests/sistema/test_contrato_api.py compara a API
com ele, então toda mudança de formato aparece no PR, explícita, para revisão.
"""

from __future__ import annotations

import json
from pathlib import Path

from financas.app import create_app
from financas.settings import Settings

CONTRACT = Path(__file__).resolve().parents[1] / "contratos" / "api.json"


FOLDER_INDEPENDENT_PARTS = 3  # módulo, arquivo e nome do modelo: o que importa para as telas


def stable_name(schema_name: str) -> str:
    """Quando dois módulos têm um modelo com o mesmo nome, o FastAPI põe o caminho inteiro no nome
    ("financas__trabalho__salario__schemas__KpisOut"). O contrato guarda só módulo, arquivo e nome
    ("salario__schemas__KpisOut"), para mudar de pasta não parecer mudança de formato."""
    parts = schema_name.split("__")
    return "__".join(parts[-FOLDER_INDEPENDENT_PARTS:]) if parts[0] == "financas" else schema_name


def current_contract() -> dict:
    spec = create_app(Settings(), web_dir=Path("inexistente")).openapi()
    spec.get("info", {}).pop("version", None)  # a versão do pacote muda a cada release; o formato não
    schemas = spec.get("components", {}).get("schemas", {})
    renames = {name: stable_name(name) for name in schemas}
    if len(set(renames.values())) != len(renames):
        raise SystemExit("Dois modelos ficariam com o mesmo nome no contrato: renomeie um deles.")
    text = json.dumps(spec)
    for old, new in renames.items():
        if old != new:
            text = text.replace(f'"#/components/schemas/{old}"', f'"#/components/schemas/{new}"')
            text = text.replace(f'"{old}":', f'"{new}":')
    return json.loads(text)


def render(spec: dict) -> str:
    return json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    CONTRACT.write_text(render(current_contract()), encoding="utf-8")
    print(f"contrato atualizado: {CONTRACT.relative_to(CONTRACT.parents[1])}")
