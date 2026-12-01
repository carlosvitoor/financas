"""Espaço de dados já processados: um arquivo JSON por ciclo do banco."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from financas.trabalho.banco_horas.domain.ledger import DayChange, StoredDay
from financas.trabalho.banco_horas.domain.models import DayRecord

_VERSION = 1


@dataclass
class CycleLedger:
    start: date
    end: date
    days: dict[date, StoredDay] = field(default_factory=dict)
    changes: list[DayChange] = field(default_factory=list)

    @property
    def updated_at(self) -> datetime | None:
        return max((d.modified for d in self.days.values()), default=None)

    def latest_punched_day(self) -> date | None:
        return max((d for d, s in self.days.items() if s.record.has_punches), default=None)


class TimesheetStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def load_all(self) -> list[CycleLedger]:
        if not self._root.is_dir():
            return []
        return sorted((self._read(p) for p in self._root.glob("*.json")), key=lambda c: c.start)

    def save(self, ledger: CycleLedger) -> None:
        """Grava de forma atômica, para não corromper o arquivo se algo falhar no meio."""
        self._root.mkdir(parents=True, exist_ok=True)
        path = self._root / f"{ledger.start.isoformat()}.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(_to_json(ledger), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, path)

    @staticmethod
    def _read(path: Path) -> CycleLedger:
        data = json.loads(path.read_text(encoding="utf-8"))
        days = {
            date.fromisoformat(k): StoredDay(
                DayRecord(date.fromisoformat(k), tuple(v["p"]), v.get("t", "")),
                v["src"],
                datetime.fromisoformat(v["mod"]),
            )
            for k, v in data["days"].items()
        }
        changes = [
            DayChange(
                date.fromisoformat(c["day"]),
                tuple(c["old"]),
                tuple(c["new"]),
                c["src"],
                datetime.fromisoformat(c["at"]),
            )
            for c in data.get("changes", [])
        ]
        return CycleLedger(
            date.fromisoformat(data["cycle_start"]), date.fromisoformat(data["cycle_end"]), days, changes
        )


def _to_json(ledger: CycleLedger) -> dict:
    return {
        "version": _VERSION,
        "cycle_start": ledger.start.isoformat(),
        "cycle_end": ledger.end.isoformat(),
        "days": {
            d.isoformat(): {
                "p": list(s.record.punches),
                "t": s.record.day_type,
                "src": s.source,
                "mod": s.modified.isoformat(),
            }
            for d, s in sorted(ledger.days.items())
        },
        "changes": [
            {"day": c.day.isoformat(), "old": list(c.old), "new": list(c.new), "src": c.source, "at": c.at.isoformat()}
            for c in ledger.changes
        ],
    }
