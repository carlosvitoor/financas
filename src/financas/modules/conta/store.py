"""Suas regras de classificação da conta: data/conta/regras.json.

{"saida": {"MARIA EXEMPLO": "Moradia"}, "entrada": {"JOSE EXEMPLO": "Não contar"}}
A regra vale para a contraparte inteira naquela direção (todos os lançamentos, passados e futuros).
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from financas.modules.conta.classify import ENTRADA, SAIDA

_LOCK = threading.Lock()


class RuleStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> dict[str, dict[str, str]]:
        if not self._path.exists():
            return {ENTRADA: {}, SAIDA: {}}
        data = json.loads(self._path.read_text(encoding="utf-8"))
        return {ENTRADA: dict(data.get(ENTRADA, {})), SAIDA: dict(data.get(SAIDA, {}))}

    def save(self, direction: str, key: str, category: str | None) -> None:
        with _LOCK:
            rules = self.load()
            if category:
                rules[direction][key] = category
            else:
                rules[direction].pop(key, None)
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_suffix(".tmp")
            body = {d: dict(sorted(r.items())) for d, r in rules.items()}
            temp.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temp, self._path)
