"""Suas regras de classificação da conta: data/conta/regras.json.

{"saida": {"MARIA EXEMPLO": "Moradia"}, "entrada": {"JOSE EXEMPLO": "Não contar"}}
A regra vale para a contraparte inteira naquela direção (todos os lançamentos, passados e futuros).
"""

from __future__ import annotations

from pathlib import Path

from financas.core.jsonfile import JsonFile
from financas.gastos.conta.classify import ENTRADA, SAIDA


class RuleStore:
    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def load(self) -> dict[str, dict[str, str]]:
        return self._rules(self._file.read(dict))

    @staticmethod
    def _rules(data: dict) -> dict[str, dict[str, str]]:
        return {ENTRADA: dict(data.get(ENTRADA, {})), SAIDA: dict(data.get(SAIDA, {}))}

    def save(self, direction: str, key: str, category: str | None) -> None:
        def change(data: dict) -> dict:
            rules = self._rules(data)
            if category:
                rules[direction][key] = category
            else:
                rules[direction].pop(key, None)
            return {d: dict(sorted(r.items())) for d, r in rules.items()}

        self._file.update(change, dict)
