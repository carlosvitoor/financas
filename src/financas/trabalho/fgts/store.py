"""Saldos de FGTS informados por você (data/processado/fgts.json), um por data."""

from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.trabalho.fgts.domain import InformedBalance


class FgtsStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> list[InformedBalance]:
        if not self._path.exists():
            return []
        data = json.loads(self._path.read_text(encoding="utf-8"))
        return [InformedBalance(date.fromisoformat(b["date"]), Decimal(b["balance"])) for b in data.get("balances", [])]

    def save(self, balance: InformedBalance) -> list[InformedBalance]:
        """Grava (substitui o da mesma data) de forma atômica."""
        balances = {b.day: b for b in self.load()}
        balances[balance.day] = balance
        ordered = sorted(balances.values(), key=lambda b: b.day)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        payload = {"balances": [{"date": b.day.isoformat(), "balance": str(b.balance)} for b in ordered]}
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self._path)
        return ordered
