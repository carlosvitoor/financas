"""data/processado/metas.json: {"sobra": "1500.00", "teto": "3000.00"}: suas metas do Painel."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from financas.analise.painel.domain import Goals
from financas.core.jsonfile import JsonFile

KEYS = {"sobra": "save", "teto": "cap"}


class Store:
    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def _read(self) -> dict:
        return self._file.read(dict)

    def load(self) -> Goals:
        data = self._read()
        return Goals(**{attr: Decimal(data[key]) for key, attr in KEYS.items() if data.get(key) is not None})

    def set(self, key: str, value: Decimal | None) -> None:
        self._file.update(lambda data: {**data, key: None if value is None else str(value)}, dict)
