from datetime import date, datetime

import pytest

from conftest import touch, write_timesheet
from financas.core.errors import InvalidFileError
from financas.core.filecache import FileCache
from financas.core.sources import FolderSource
from financas.trabalho.banco_horas.domain.rules import BankRules
from financas.trabalho.banco_horas.infra.timesheet_ingestor import TimesheetIngestor
from financas.trabalho.banco_horas.infra.timesheet_repository import TimesheetRepository
from financas.trabalho.banco_horas.infra.timesheet_store import TimesheetStore
from test_api import make_client

DAY = ["09:00", "18:00"]
NOV = {date(2026, 11, 11): DAY, date(2026, 11, 12): DAY}
NAME = "ponto_2026-11-11_a_2026-11-12.xlsx"


def build(tmp_path):
    inbox = tmp_path / "ponto"
    inbox.mkdir(exist_ok=True)
    ingestor = TimesheetIngestor(
        FolderSource(inbox, [".xlsx"]), FileCache(), TimesheetStore(tmp_path / "processado"), BankRules()
    )
    return inbox, TimesheetRepository(ingestor)


def names(folder):
    return sorted(p.name for p in folder.iterdir())


def test_loose_file_is_renamed_keeping_mtime_and_data(tmp_path):
    inbox, repo = build(tmp_path)
    path = write_timesheet(inbox / "PES_12345 (2).xlsx", NOV)
    touch(path, datetime(2026, 11, 20))
    data = repo.load()
    assert names(inbox) == [NAME]
    assert (inbox / NAME).stat().st_mtime == datetime(2026, 11, 20).timestamp()
    assert sorted(data.days) == sorted(NOV)
    assert [f.name for f in data.report.files] == [NAME]


def test_same_period_gets_suffix_and_newest_still_wins(tmp_path):
    inbox, repo = build(tmp_path)
    old = write_timesheet(inbox / "a.xlsx", {**NOV, date(2026, 11, 11): ["09:00", "20:01"]})
    new = write_timesheet(inbox / "b.xlsx", {**NOV, date(2026, 11, 11): ["09:00", "20:00"]})
    touch(old, datetime(2026, 11, 18))
    touch(new, datetime(2026, 11, 26))
    data = repo.load()
    assert names(inbox) == [NAME, "ponto_2026-11-11_a_2026-11-12_2.xlsx"]
    assert data.days[date(2026, 11, 11)].punches == (540, 1200)


def test_rename_updates_origin_of_already_processed_days(tmp_path):
    inbox, repo = build(tmp_path)
    first = write_timesheet(inbox / "velho.xlsx", {date(2026, 11, 11): ["09:00", "20:01"]})
    touch(first, datetime(2026, 11, 18))
    # simula dados processados antes desta versão: grava com o nome antigo e restaura o arquivo
    content = first.read_bytes()
    repo.load()
    renamed = inbox / "ponto_2026-11-11_a_2026-11-11.xlsx"
    renamed.rename(first)
    assert first.read_bytes() == content
    ledgers = TimesheetStore(tmp_path / "processado").load_all()
    for ledger in ledgers:
        for day, stored in ledger.days.items():
            ledger.days[day] = type(stored)(stored.record, "velho.xlsx", stored.modified)
        TimesheetStore(tmp_path / "processado").save(ledger)

    data = repo.load()
    sources = {s.source for c in data.cycles for s in c.days.values()}
    assert sources == {"ponto_2026-11-11_a_2026-11-11.xlsx"}
    assert data.report.files[0].in_use == 1


def test_non_timesheet_and_standard_files_are_left_alone(tmp_path):
    inbox, repo = build(tmp_path)
    write_timesheet(inbox / "banco-horas-periodo-225.xlsx", NOV, header="Outra coisa")
    write_timesheet(inbox / NAME, NOV)
    repo.load()
    assert names(inbox) == ["banco-horas-periodo-225.xlsx", NAME]


def test_add_file_validates_and_saves_with_standard_name(tmp_path):
    inbox, repo = build(tmp_path)
    content = write_timesheet(tmp_path / "enviado.xlsx", NOV).read_bytes()
    added = repo.add(content)
    assert (added.name, added.days, added.duplicate) == (NAME, 2, False)
    assert names(inbox) == [NAME]
    assert date(2026, 11, 12) in repo.load().days

    again = repo.add(content)
    assert again.duplicate
    assert again.name == NAME
    assert names(inbox) == [NAME]


def test_add_file_rejects_what_is_not_a_timesheet(tmp_path):
    inbox, repo = build(tmp_path)
    with pytest.raises(InvalidFileError):
        repo.add(b"isto nao e uma planilha")
    other = write_timesheet(tmp_path / "x.xlsx", NOV, header="Outra coisa").read_bytes()
    with pytest.raises(InvalidFileError):
        repo.add(other)
    assert names(inbox) == []


def test_upload_endpoint(tmp_path):
    client = make_client(tmp_path, with_data=False)
    content = write_timesheet(tmp_path / "meu ponto.xlsx", NOV).read_bytes()
    response = client.post("/api/banco-horas/ponto", content=content, headers={"X-Filename": "meu%20ponto.xlsx"})
    assert response.status_code == 200
    body = response.json()
    assert body["original"] == "meu ponto.xlsx"
    assert body["name"] == NAME
    assert not body["duplicate"]
    assert client.get("/api/banco-horas/resumo").json()["as_of"] == "2026-11-12"

    bad = client.post("/api/banco-horas/ponto", content=b"lixo")
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_file"
    assert client.post("/api/banco-horas/ponto", content=b"").status_code == 422
