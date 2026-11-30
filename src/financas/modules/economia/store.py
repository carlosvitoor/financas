"""Suas escolhas de Onde economizar (meta, meses de reserva, quanto já tem guardado): data/processado/economia.json."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

D = Decimal


@dataclass
class Settings:
    goal_pct: Decimal = D(0)  # % do salário para guardar (0 = primeiro caber no salário)
    reserve_months: int = 6  # meses de gastos essenciais
    reserve_now: Decimal = D(0)  # quanto você já tem guardado para a reserva


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> Settings:
        if not self._path.exists():
            return Settings()
        data = json.loads(self._path.read_text(encoding="utf-8"))
        return Settings(
            D(str(data.get("meta_pct", 0))), int(data.get("reserva_meses", 6)), D(str(data.get("reserva_atual", 0)))
        )

    def save(self, s: Settings) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(
                {
                    "meta_pct": float(s.goal_pct),
                    "reserva_meses": s.reserve_months,
                    "reserva_atual": float(s.reserve_now),
                },
                indent=1,
            ),
            encoding="utf-8",
        )
        os.replace(temp, self._path)
