"""O que você informa sobre o seu dinheiro: data/processado/patrimonio.json.

- cofrinho: o saldo que você viu no app do banco, e em que dia;
- faturas_abertas: o parcial de cada fatura aberta (a leitura mais recente);
- leituras: o histórico dessas leituras por cartão (uma por dia, as últimas 90), para saber o que entrou desde
  a anterior.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.core.jsonfile import JsonFile

D = Decimal
KEEP = 90  # leituras guardadas por cartão


@dataclass
class Saved:
    value: Decimal | None = None
    day: date | None = None


def _saved(data: dict) -> Saved:
    return Saved(
        D(str(data["valor"])) if "valor" in data else None,
        date.fromisoformat(data["data"]) if "data" in data else None,
    )


class Store:
    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def load(self) -> Saved:
        return _saved(self._file.read(dict).get("cofrinho", {}))

    def save(self, value: Decimal, day: date) -> None:
        def change(data: dict) -> dict:
            data["cofrinho"] = {"valor": float(value), "data": day.isoformat()}
            return data

        self._file.update(change, dict)

    def open_bills(self) -> dict[str, Saved]:
        """Valor parcial da fatura aberta de cada cartão (a leitura mais recente)."""
        return {card: _saved(v) for card, v in self._file.read(dict).get("faturas_abertas", {}).items()}

    def readings(self, card: str) -> list[Saved]:
        """As leituras da fatura aberta do cartão, da mais antiga para a mais nova."""
        raw = self._file.read(dict).get("leituras", {}).get(card, [])
        return sorted((_saved(r) for r in raw), key=lambda s: s.day or date.min)

    def save_open_bill(self, card: str, value: Decimal | None, day: date) -> None:
        def change(data: dict) -> dict:
            bills = data.setdefault("faturas_abertas", {})
            history = data.setdefault("leituras", {})
            if value is None:
                bills.pop(card, None)
                return data
            entry = {"valor": float(value), "data": day.isoformat()}
            bills[card] = entry
            kept = [r for r in history.get(card, []) if r.get("data") != entry["data"]] + [entry]
            history[card] = sorted(kept, key=lambda r: r["data"])[-KEEP:]
            return data

        self._file.update(change, dict)
