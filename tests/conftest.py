from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from financas.app import create_app
from financas.core.calendar import BrazilCalendar
from financas.settings import Settings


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


def make_client(tmp_path, with_data=True, create_folders=True, projection=False):
    """O sistema completo (todas as telas) sobre pastas temporárias, com ponto sintético de 9h por dia útil."""
    ponto, holerites = tmp_path / "ponto", tmp_path / "holerites"
    if create_folders:
        ponto.mkdir()
        holerites.mkdir()
    if with_data:
        rows = {d: ["09:00", "12:00", "13:00", "19:00"] for d in workdays(date(2026, 10, 12), 30)}
        write_timesheet(ponto / "ponto.xlsx", rows)
    config = tmp_path / "settings.json"
    config.write_text(
        json.dumps(
            {
                "sources": {
                    "timesheets": str(ponto),
                    "payslips": str(holerites),
                    "processed": str(tmp_path / "processado"),
                    "mercado_livre": str(tmp_path / "mercado-livre"),
                    "cartoes": str(tmp_path / "cartoes"),
                    "conta": str(tmp_path / "conta"),
                    "revenda": str(tmp_path / "revenda"),
                },
                "payroll": {"salary": "9200", "dsr_pct": "20", "ir_pct": "27.5"},
                "open_browser": False,
                "banco_horas": {"projection": projection},
            }
        )
    )
    return TestClient(create_app(Settings.load(config)))
