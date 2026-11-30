"""Regras de empilhamento do ponto: como um dia novo se combina com o que já foi processado.

Um ciclo do banco é "fechado" depois da data de corte (último dia do ciclo): seus dias já
guardados não mudam mais. O ciclo atual aceita atualização: vale a versão do arquivo mais recente.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from financas.trabalho.banco_horas.domain.models import DayRecord


@dataclass(frozen=True)
class StoredDay:
    record: DayRecord
    source: str  # nome do arquivo de onde veio
    modified: datetime  # data de modificação desse arquivo


@dataclass(frozen=True)
class DayChange:
    day: date
    old: tuple[int, ...]
    new: tuple[int, ...]
    source: str
    at: datetime


class MergeKind(Enum):
    ADDED = "added"  # dia novo
    UPDATED = "updated"  # ciclo atual: arquivo mais recente trouxe outra versão
    UNCHANGED = "unchanged"  # já estava igual
    OUTDATED = "outdated"  # versão mais antiga ou em branco: ignorada
    CONFLICT = "conflict"  # ciclo fechado: versão diferente ignorada


@dataclass(frozen=True)
class MergeResult:
    kind: MergeKind
    stored: StoredDay
    change: DayChange | None = None


def merge_day(existing: StoredDay | None, incoming: StoredDay, *, frozen: bool) -> MergeResult:
    """Decide o que fazer com um dia vindo de um arquivo. `frozen` = ciclo já fechado."""
    if existing is None:
        return MergeResult(MergeKind.ADDED, incoming)
    old, new = existing.record, incoming.record
    if old.punches == new.punches:
        return MergeResult(MergeKind.UNCHANGED, existing)
    if not new.has_punches:
        return MergeResult(MergeKind.OUTDATED, existing)  # dia em branco nunca apaga dia registrado
    change = DayChange(old.day, old.punches, new.punches, incoming.source, incoming.modified)
    if frozen:
        return MergeResult(MergeKind.CONFLICT, existing, change)
    if incoming.modified < existing.modified:
        return MergeResult(MergeKind.OUTDATED, existing, change)
    merged = DayRecord(new.day, new.punches, new.day_type or old.day_type)
    return MergeResult(MergeKind.UPDATED, StoredDay(merged, incoming.source, incoming.modified), change)
