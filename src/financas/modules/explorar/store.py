"""Suas visões salvas: data/processado/visoes.json (uma lista de perguntas prontas para a tela)."""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


class ViewStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        data = json.loads(self._path.read_text(encoding="utf-8"))
        return list(data.get("visoes", []))

    def save(self, view: dict[str, Any]) -> dict[str, Any]:
        """Cria (sem id, ou a partir de uma sugestão) ou substitui (com id) uma visão. Devolve a gravada."""
        with _LOCK:
            views = self.load()
            view = {**view, "suggested": False}
            if not view.get("id") or view["id"].startswith("sug-"):
                view["id"] = f"{_slug(view['name'])}-{uuid.uuid4().hex[:6]}"
            views = [v for v in views if v.get("id") != view["id"]] + [view]
            self._write(views)
            return view

    def delete(self, view_id: str) -> bool:
        with _LOCK:
            views = self.load()
            kept = [v for v in views if v.get("id") != view_id]
            if len(kept) == len(views):
                return False
            self._write(kept)
            return True

    def _write(self, views: list[dict[str, Any]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.write_text(json.dumps({"visoes": views}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self._path)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "visao"
