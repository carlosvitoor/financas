from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class DayRecord:
    """Um dia do espelho de ponto."""

    day: date
    punches: tuple[int, ...]  # minutos desde 00:00, na ordem entrada/saída
    day_type: str = ""        # rótulo da fonte, ex.: "Feriado"

    @property
    def has_punches(self) -> bool:
        return bool(self.punches)


@dataclass(frozen=True)
class SubPeriod:
    """Mês de apuração do banco (dia 11 ao dia 10)."""

    start: date
    end: date
