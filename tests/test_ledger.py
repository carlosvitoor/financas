from datetime import date, datetime

from financas.trabalho.banco_horas.domain.ledger import MergeKind, StoredDay, merge_day
from financas.trabalho.banco_horas.domain.models import DayRecord

DAY = date(2026, 11, 11)
OLD, NEW = datetime(2026, 11, 18), datetime(2026, 11, 26)


def stored(punches, modified=OLD, source="a.xlsx", day_type=""):
    return StoredDay(DayRecord(DAY, tuple(punches), day_type), source, modified)


def test_new_day_is_added_even_in_closed_cycle():
    assert merge_day(None, stored([540, 1200]), frozen=True).kind is MergeKind.ADDED


def test_identical_day_is_unchanged():
    assert merge_day(stored([540, 1200]), stored([540, 1200], NEW), frozen=False).kind is MergeKind.UNCHANGED


def test_open_cycle_newer_file_updates_and_logs_change():
    result = merge_day(stored([540, 1201]), stored([540, 1200], NEW, "b.xlsx"), frozen=False)
    assert result.kind is MergeKind.UPDATED
    assert result.stored.record.punches == (540, 1200)
    assert result.stored.source == "b.xlsx"
    assert result.change.old == (540, 1201)
    assert result.change.new == (540, 1200)


def test_open_cycle_older_file_does_not_overwrite():
    result = merge_day(stored([540, 1200], NEW), stored([540, 1300], OLD), frozen=False)
    assert result.kind is MergeKind.OUTDATED
    assert result.stored.record.punches == (540, 1200)


def test_closed_cycle_is_frozen_and_reports_conflict():
    result = merge_day(stored([540, 1200]), stored([540, 1300], NEW), frozen=True)
    assert result.kind is MergeKind.CONFLICT
    assert result.stored.record.punches == (540, 1200)
    assert result.change is not None


def test_blank_day_never_erases_a_registered_day():
    for frozen in (True, False):
        result = merge_day(stored([540, 1200]), stored([], NEW), frozen=frozen)
        assert result.kind is MergeKind.OUTDATED
        assert result.stored.record.punches == (540, 1200)


def test_update_keeps_existing_day_type_when_new_one_is_empty():
    result = merge_day(stored([540, 1200], day_type="Normal"), stored([540, 1210], NEW), frozen=False)
    assert result.stored.record.day_type == "Normal"
