from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class DayRecord:
    """Um dia do espelho de ponto."""

    day: date
    punches: tuple[int, ...]  # minutos desde 00:00, na ordem entrada/saída
    day_type: str = ""  # rótulo da fonte, ex.: "Feriado"

    @property
    def has_punches(self) -> bool:
        return bool(self.punches)

    @property
    def is_open(self) -> bool:
        """Batida ímpar: a última entrada ainda não tem saída (dia em andamento ou saída esquecida)."""
        return len(self.punches) % 2 == 1


@dataclass(frozen=True)
class SubPeriod:
    """Mês de apuração do banco (dia 11 ao dia 10)."""

    start: date
    end: date
