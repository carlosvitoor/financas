"""Saldos de FGTS informados por você (data/processado/fgts.json), um por data."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.core.jsonfile import JsonFile
from financas.trabalho.fgts.domain import InformedBalance


class FgtsStore:
    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def load(self) -> list[InformedBalance]:
        data = self._file.read(dict)
        return [InformedBalance(date.fromisoformat(b["date"]), Decimal(b["balance"])) for b in data.get("balances", [])]

    def save(self, balance: InformedBalance) -> list[InformedBalance]:
        """Grava (substitui o da mesma data) de forma atômica."""
        balances = {b.day: b for b in self.load()}
        balances[balance.day] = balance
        ordered = sorted(balances.values(), key=lambda b: b.day)
        self._file.write({"balances": [{"date": b.day.isoformat(), "balance": str(b.balance)} for b in ordered]})
        return ordered
