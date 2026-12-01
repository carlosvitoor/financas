from datetime import date, datetime

import pytest

from conftest import touch, write_timesheet
from financas.core.errors import SourceUnavailableError
from financas.core.filecache import FileCache
from financas.core.sources import FolderSource
from financas.trabalho.banco_horas.domain.rules import BankRules
from financas.trabalho.banco_horas.infra.timesheet_ingestor import TimesheetIngestor
from financas.trabalho.banco_horas.infra.timesheet_repository import TimesheetRepository
from financas.trabalho.banco_horas.infra.timesheet_store import TimesheetStore

DAY = ["09:00", "18:00"]


def build(tmp_path):
    inbox = tmp_path / "ponto"
    inbox.mkdir(exist_ok=True)
    ingestor = TimesheetIngestor(
        FolderSource(inbox, [".xlsx"]), FileCache(), TimesheetStore(tmp_path / "processado"), BankRules()
    )
    return inbox, TimesheetRepository(ingestor)


def test_overlapping_period_files_are_stacked_without_duplicates(tmp_path):
    inbox, repo = build(tmp_path)
    a = write_timesheet(inbox / "a.xlsx", {date(2026, 11, 11): DAY, date(2026, 11, 12): DAY})
    b = write_timesheet(inbox / "b.xlsx", {date(2026, 11, 12): DAY, date(2026, 11, 13): DAY})
    touch(a, datetime(2026, 11, 14))
    touch(b, datetime(2026, 11, 20))
    days = repo.load().days
    assert sorted(days) == [date(2026, 11, 11), date(2026, 11, 12), date(2026, 11, 13)]


def test_processed_data_survives_deleting_the_source_files(tmp_path):
    inbox, repo = build(tmp_path)
    write_timesheet(inbox / "a.xlsx", {date(2026, 11, 11): DAY})
    assert repo.load().days
    for path in inbox.iterdir():  # o arquivo já foi renomeado para o padrão
        path.unlink()
    assert date(2026, 11, 11) in repo.load().days


def test_open_cycle_is_updated_and_change_is_logged(tmp_path):
    inbox, repo = build(tmp_path)
    old = write_timesheet(inbox / "old.xlsx", {date(2026, 11, 11): ["09:00", "20:01"]})
    touch(old, datetime(2026, 11, 18))
    repo.load()
    new = write_timesheet(inbox / "new.xlsx", {date(2026, 11, 11): ["09:00", "20:00"]})
    touch(new, datetime(2026, 11, 26))
    data = repo.load()
    assert data.days[date(2026, 11, 11)].punches == (540, 1200)
    changes = [c for cycle in data.cycles for c in cycle.changes]
    assert [(c.old, c.new) for c in changes] == [((540, 1201), (540, 1200))]


def test_closed_cycle_ignores_later_files_and_reports_conflict(tmp_path):
    inbox, repo = build(tmp_path)
    first = write_timesheet(
        inbox / "a.xlsx", {date(2026, 10, 9): DAY, date(2026, 10, 12): DAY}
    )  # ciclo anterior fecha em 10/10
    touch(first, datetime(2026, 10, 20))
    repo.load()
    later = write_timesheet(inbox / "b.xlsx", {date(2026, 10, 9): ["09:00", "21:00"]})
    touch(later, datetime(2026, 11, 26))
    data = repo.load()
    assert data.days[date(2026, 10, 9)].punches == (540, 1080)
    assert len(data.report.conflicts) == 1
    assert data.report.warnings


def test_first_load_of_a_closed_cycle_takes_the_newest_file(tmp_path):
    inbox, repo = build(tmp_path)
    old = write_timesheet(inbox / "old.xlsx", {date(2026, 10, 9): ["09:00", "18:00"], date(2026, 10, 12): DAY})
    new = write_timesheet(inbox / "new.xlsx", {date(2026, 10, 9): ["09:00", "19:00"]})
    touch(old, datetime(2026, 10, 20))
    touch(new, datetime(2026, 11, 26))
    assert repo.load().days[date(2026, 10, 9)].punches == (540, 1140)


def test_each_cycle_gets_its_own_file(tmp_path):
    inbox, repo = build(tmp_path)
    write_timesheet(inbox / "a.xlsx", {date(2026, 10, 9): DAY, date(2026, 10, 12): DAY})
    repo.load()
    names = sorted(p.name for p in (tmp_path / "processado").glob("*.json"))
    assert names == ["2026-06-11.json", "2026-10-11.json"]


def test_rereading_is_idempotent(tmp_path):
    inbox, repo = build(tmp_path)
    write_timesheet(inbox / "a.xlsx", {date(2026, 11, 11): DAY})
    first = repo.load()
    second = repo.load()
    assert first.days == second.days
    assert not any(c.changes for c in second.cycles)


def test_missing_inbox_uses_processed_data_but_fails_when_empty(tmp_path):
    inbox, repo = build(tmp_path)
    write_timesheet(inbox / "a.xlsx", {date(2026, 11, 11): DAY})
    repo.load()
    for f in inbox.iterdir():
        f.unlink()
    inbox.rmdir()
    data = repo.load()
    assert data.days
    assert data.report.warnings
    empty = TimesheetRepository(
        TimesheetIngestor(
            FolderSource(tmp_path / "nao-existe", [".xlsx"]),
            FileCache(),
            TimesheetStore(tmp_path / "vazio"),
            BankRules(),
        )
    )
    with pytest.raises(SourceUnavailableError):
        empty.load()
