"""Contrato e amortizações que você registra (data/processado/financiamento.json)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.analise.financiamento.domain import Contract, Paid
from financas.core.jsonfile import JsonFile


class FinancingStore:
    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def _read(self) -> dict:
        return self._file.read(dict)

    def _write(self, data: dict) -> None:
        self._file.write(data)

    def contract(self) -> Contract | None:
        c = self._read().get("contract")
        if not c:
            return None
        return Contract(date.fromisoformat(c["date"]), Decimal(c["amount"]), Decimal(c["rate_year"]), int(c["months"]))

    def paid(self) -> list[Paid]:
        items = self._read().get("amortizations", [])
        return sorted((Paid(date.fromisoformat(p["date"]), Decimal(p["amount"])) for p in items), key=lambda p: p.day)

    def save_contract(self, c: Contract) -> None:
        data = self._read()
        data["contract"] = {
            "date": c.day.isoformat(),
            "amount": str(c.amount),
            "rate_year": str(c.rate_year),
            "months": c.months,
        }
        self._write(data)

    def add(self, p: Paid) -> None:
        data = self._read()
        data.setdefault("amortizations", []).append({"date": p.day.isoformat(), "amount": str(p.amount)})
        self._write(data)

    def remove(self, index: int) -> None:
        """Tira a amortização de posição `index` na lista ordenada por data."""
        paid = self.paid()
        if 0 <= index < len(paid):
            del paid[index]
            data = self._read()
            data["amortizations"] = [{"date": p.day.isoformat(), "amount": str(p.amount)} for p in paid]
            self._write(data)
