"""Contrato de fonte de dados para a tela "Monte sua visão".

Um módulo que tem dados que valem explorar declara `datasets` no seu ModuleSpec: uma tupla de
DatasetSpec. Cada um devolve uma tabela plana (linhas com campos tipados). A tela de exploração só
conhece este contrato: agrupa, filtra e soma qualquer fonte do mesmo jeito. Para uma fonte nova
aparecer lá, basta o módulo dela declarar um DatasetSpec.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from financas.context import AppContext

# Tipos de campo. Os de texto/data servem para agrupar e filtrar; os numéricos, para medir.
DATE = "date"  # datetime.date
MONTH = "month"  # "AAAA-MM"
TEXT = "text"
BOOL = "bool"
MONEY = "money"  # Decimal em reais
HOURS = "hours"  # Decimal em horas (1.5 = 1h30)
NUMBER = "number"

DIMENSIONS = (DATE, MONTH, TEXT, BOOL)
MEASURES = (MONEY, HOURS, NUMBER)


@dataclass(frozen=True)
class Field:
    id: str
    label: str
    kind: str
    hint: str = ""

    @property
    def numeric(self) -> bool:
        return self.kind in MEASURES


@dataclass
class Dataset:
    fields: list[Field]
    rows: list[dict[str, Any]]
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def field(self, field_id: str) -> Field | None:
        return next((f for f in self.fields if f.id == field_id), None)


@dataclass(frozen=True)
class DatasetSpec:
    id: str  # único entre todos os módulos (ex.: "ponto-dias")
    label: str  # nome para exibir
    description: str  # uma frase: o que é cada linha
    load: Callable[[AppContext, date], Dataset]
