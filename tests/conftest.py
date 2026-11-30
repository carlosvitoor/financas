from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from openpyxl import Workbook

from financas.core.calendar import BrazilCalendar


@pytest.fixture
def calendar() -> BrazilCalendar:
    return BrazilCalendar()


def write_timesheet(path: Path, rows: dict[date, list[str]], header: str = "Entrada") -> Path:
    """Planilha mínima no formato do espelho: cabeçalho "Entrada" e uma linha por dia."""
    book = Workbook()
    sheet = book.active
    sheet.append([None, "Data", None, "Dia", header, "Saída", header, "Saída"])
    names = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
    for day, punches in sorted(rows.items()):
        sheet.append([None, datetime(day.year, day.month, day.day), None, names[day.weekday()], *punches])
    book.save(path)
    return path


def touch(path: Path, when: datetime) -> None:
    stamp = when.timestamp()
    os.utime(path, (stamp, stamp))


def workdays(start: date, count: int) -> list[date]:
    days, day = [], start
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days
