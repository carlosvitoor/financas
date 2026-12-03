from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from financas.trabalho.banco_horas.domain.models import DayRecord
from financas.trabalho.banco_horas.infra.timesheet_ingestor import AddedTimesheet, IngestionReport, TimesheetIngestor
from financas.trabalho.banco_horas.infra.timesheet_store import CycleLedger


@dataclass(frozen=True)
class TimesheetData:
    days: dict[date, DayRecord]
    cycles: list[CycleLedger]
    report: IngestionReport


class TimesheetRepository:
    """Processa a pasta de entrada e devolve todos os dias já empilhados, de todos os ciclos."""

    def __init__(self, ingestor: TimesheetIngestor, since: date | None = None) -> None:
        self._ingestor = ingestor
        self._since = since  # ciclos que acabaram antes disso não contam

    def load(self) -> TimesheetData:
        cycles, report = self._ingestor.ingest()
        if self._since:
            cycles = [c for c in cycles if c.end >= self._since]
        days = {
            day: stored.record
            for ledger in cycles
            for day, stored in ledger.days.items()
            if not self._since or day >= self._since
        }
        return TimesheetData(days, cycles, report)

    def add(self, content: bytes) -> AddedTimesheet:
        """Grava um espelho enviado (nome padronizado) e já processa a pasta."""
        added = self._ingestor.add_file(content)
        self.load()
        return added
