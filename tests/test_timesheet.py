from datetime import date

from conftest import write_timesheet
from financas.trabalho.banco_horas.infra.readers.planilha_entradas import parse_timesheet


def test_parser_reads_punches_and_skips_weekday_labels(tmp_path):
    path = write_timesheet(tmp_path / "a.xlsx", {date(2026, 11, 25): ["09:59", "12:10", "13:10", "19:59"]})
    days = parse_timesheet(path)
    assert days[date(2026, 11, 25)].punches == (599, 730, 790, 1199)


def test_parser_ignores_sheets_without_entry_header(tmp_path):
    path = write_timesheet(tmp_path / "x.xlsx", {date(2026, 11, 25): ["09:00", "18:00"]}, header="Outro")
    assert parse_timesheet(path) == {}
