"""Onde ficam o saldo do cofrinho que você informou e o parcial das faturas abertas: data/processado/patrimonio.json."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

D = Decimal


@dataclass
class Saved:
    value: Decimal | None = None
    day: date | None = None


class Store:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _raw(self) -> dict:
        return json.loads(self._path.read_text(encoding="utf-8")) if self._path.exists() else {}

    def _write(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, self._path)

    @staticmethod
    def _saved(data: dict) -> Saved:
        return Saved(
            D(str(data["valor"])) if "valor" in data else None,
            date.fromisoformat(data["data"]) if "data" in data else None,
        )

    def load(self) -> Saved:
        return self._saved(self._raw().get("cofrinho", {}))

    def save(self, value: Decimal, day: date) -> None:
        data = self._raw()
        data["cofrinho"] = {"valor": float(value), "data": day.isoformat()}
        self._write(data)

    def open_bills(self) -> dict[str, Saved]:
        """Valor parcial da fatura aberta de cada cartão, como você vê no app do banco."""
        return {card: self._saved(v) for card, v in self._raw().get("faturas_abertas", {}).items()}

    def save_open_bill(self, card: str, value: Decimal | None, day: date) -> None:
        data = self._raw()
        bills = data.setdefault("faturas_abertas", {})
        if value is None:
            bills.pop(card, None)
        else:
            bills[card] = {"valor": float(value), "data": day.isoformat()}
        self._write(data)
