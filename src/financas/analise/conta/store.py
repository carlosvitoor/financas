"""data/processado/conta_corrente.json: {"revenda": [ids]}: Pix que você marcou como da Revenda."""

from __future__ import annotations

from pathlib import Path

from financas.core.jsonfile import JsonFile


class Store:
    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def resale(self) -> set[str]:
        return set(self._file.read(dict).get("revenda", []))

    def set_resale(self, move_id: str, on: bool) -> None:
        def change(data: dict) -> dict:
            ids = set(data.get("revenda", []))
            ids.add(move_id) if on else ids.discard(move_id)
            return {**data, "revenda": sorted(ids)}

        self._file.update(change, dict)
