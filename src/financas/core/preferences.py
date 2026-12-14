"""Suas decisões pessoais, fora do código: data/processado/preferencias.json.

O código tem padrões neutros; o arquivo guarda o que é seu (despesas pagas por sessão semanal).
Campo ausente no arquivo = padrão; campo que o sistema não usa mais é ignorado.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field


class Preferences(BaseModel):
    # Despesas fixas pagas por sessão semanal (o Pix paga as sessões desde o anterior): preço da sessão
    sessoes_semanais: dict[str, Decimal] = Field(default_factory=dict)
    # Dia da semana de cada uma ("sexta"): o mês vale as sessões que caem nesse dia
    dia_das_sessoes: dict[str, str] = Field(default_factory=dict)

    def session_weekday(self, name: str) -> int | None:
        """0 = segunda ... 6 = domingo; None se você não disse o dia."""
        day = self.dia_das_sessoes.get(name, "").strip().lower()
        return next((i for i, w in enumerate(WEEKDAYS) if day.startswith(w[:3])), None)

    @classmethod
    def load(cls, path: Path | None) -> Preferences:
        if path is None or not path.exists():
            return cls()
        return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))


WEEKDAYS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
DEFAULTS = Preferences()
