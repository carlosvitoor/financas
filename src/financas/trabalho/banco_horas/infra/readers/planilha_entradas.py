"""Planilhas de espelho de ponto (.xlsx) com cabeçalho "Entrada": Espelho do portal e relatórios PES."""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from financas.core.readers import Reader
from financas.trabalho.banco_horas.domain.models import DayRecord

_TIME = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?$")
_WEEKDAY = re.compile(r"^(seg|ter|qua|qui|sex|s[áa]b|dom)", re.I)
_ENTRY_HEADER = re.compile(r"^Entrada(\s*1)?$", re.I)
_HEADER_SCAN_ROWS = 40
_PUNCH_SCAN_COLUMNS = 16


def parse_timesheet(path: Path) -> dict[date, DayRecord]:
    """Todos os dias das abas que têm cabeçalho "Entrada"; outras abas são ignoradas."""
    from openpyxl import load_workbook  # noqa: PLC0415 - biblioteca pesada: só carrega quando há arquivo para ler

    workbook = load_workbook(path, data_only=True, read_only=True)
    days: dict[date, DayRecord] = {}
    try:
        for sheet in workbook.worksheets:
            rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            if _has_entry_header(rows[:_HEADER_SCAN_ROWS]):
                for row in rows:
                    record = _parse_row(row)
                    if record:
                        days[record.day] = record
    finally:
        workbook.close()
    return days


def _has_entry_header(rows: list[list]) -> bool:
    return any(isinstance(c, str) and _ENTRY_HEADER.match(c.strip()) for row in rows for c in row if c)


def _parse_row(row: list) -> DayRecord | None:
    index = next((i for i in range(min(3, len(row))) if isinstance(row[i], (datetime, date))), None)
    if index is None:
        return None
    value = row[index]
    day = value.date() if isinstance(value, datetime) else value
    punches: list[int] = []
    day_type = ""
    for cell in row[index + 1 : index + _PUNCH_SCAN_COLUMNS]:
        if cell is None or (isinstance(cell, str) and not cell.strip()):
            continue
        if not isinstance(cell, str):
            break
        text = cell.strip()
        match = _TIME.match(text)
        if match:
            punches.append(int(match.group(1)) * 60 + int(match.group(2)))
        elif not _WEEKDAY.match(text):
            day_type = text
            break
    return DayRecord(day, tuple(punches), day_type)


READER = Reader(
    id="planilha_entradas",
    name="Espelho de ponto (.xlsx com coluna Entrada)",
    detects=lambda sample: any(_ENTRY_HEADER.match(line) for line in sample.splitlines()),
    parse=parse_timesheet,
)
