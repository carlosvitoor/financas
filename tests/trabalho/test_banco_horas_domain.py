from datetime import date
from decimal import Decimal

from financas.trabalho.banco_horas.domain.caps import apply_monthly_caps
from financas.trabalho.banco_horas.domain.day_credit import daily_credit, punched_minutes, worked_minutes
from financas.trabalho.banco_horas.domain.models import DayRecord
from financas.trabalho.banco_horas.domain.payout import hour_values, payout_gross
from financas.trabalho.banco_horas.domain.periods import cycle_of
from financas.trabalho.banco_horas.domain.rules import BankRules

RULES = BankRules()


def m(hhmm: str) -> int:
    h, mm = hhmm.split(":")
    return int(h) * 60 + int(mm)


def record(day: date, *times: str, day_type: str = "") -> DayRecord:
    return DayRecord(day, tuple(m(t) for t in times), day_type)


def test_overnight_pair_crosses_midnight():
    assert punched_minutes((m("22:00"), m("03:01"))) == 301


def test_workday_over_eight_hours_credits_the_difference(calendar):
    day = record(date(2026, 11, 24), "09:00", "13:30", "14:30", "19:48")
    assert daily_credit(day, calendar, RULES) == Decimal(108)


def test_tolerance_ignores_up_to_ten_minutes(calendar):
    day = record(date(2026, 10, 21), "07:54", "12:07", "13:52", "17:44")  # 485 min
    assert worked_minutes(day, calendar, RULES) == 480
    assert daily_credit(day, calendar, RULES) == 0


def test_saturday_counts_one_to_one(calendar):
    assert daily_credit(record(date(2026, 10, 24), "09:00", "19:00"), calendar, RULES) == Decimal(600)


def test_sunday_and_holiday_get_forty_percent(calendar):
    sunday = record(date(2026, 11, 22), "15:36", "22:25")  # 409 min
    assert daily_credit(sunday, calendar, RULES) == Decimal("572.6")
    holiday = record(date(2026, 11, 20), "09:00", "12:00")
    assert daily_credit(holiday, calendar, RULES) == Decimal(180) * Decimal("1.4")


def test_workday_without_punches_is_neutral(calendar):
    assert daily_credit(DayRecord(date(2026, 11, 25), ()), calendar, RULES) == 0


def test_day_without_exit_punch_stays_out_of_the_bank(calendar):
    """Entrou 10:13, almoço 15:05-16:34 e ainda não saiu: não vira débito de 2h08."""
    day = record(date(2026, 12, 2), "10:13", "15:05", "16:34")
    assert day.is_open
    assert worked_minutes(day, calendar, RULES) == 292  # o que já tem par entrada/saída
    assert daily_credit(day, calendar, RULES) == 0
    assert not record(date(2026, 12, 2), "10:13", "15:05").is_open


def test_source_label_marks_holiday(calendar):
    day = record(date(2026, 6, 4), "09:00", "10:00", day_type="Feriado")
    assert daily_credit(day, calendar, RULES) == Decimal(60) * Decimal("1.4")


def test_cycle_of_current_and_boundary_dates():
    subs = cycle_of(date(2026, 11, 25), RULES)
    assert [(s.start, s.end) for s in subs] == [
        (date(2026, 10, 11), date(2026, 11, 10)),
        (date(2026, 11, 11), date(2026, 12, 10)),
        (date(2026, 12, 11), date(2027, 1, 10)),
        (date(2027, 1, 11), date(2027, 2, 10)),
    ]
    last_day = cycle_of(date(2026, 10, 10), RULES)
    assert last_day[0].start == date(2026, 6, 11)
    assert last_day[-1].end == date(2026, 10, 10)


def test_monthly_caps():
    assert apply_monthly_caps(Decimal(81 * 60 + 58), RULES).excess == Decimal(31 * 60 + 58)
    assert apply_monthly_caps(Decimal(81 * 60 + 58), RULES).into_bank == Decimal(3000)
    assert apply_monthly_caps(Decimal(-50 * 60), RULES).into_bank == Decimal(-2400)


def test_payout_uses_tiers():
    rate = Decimal(100)
    assert payout_gross(Decimal(60), rate, RULES.payout_tiers) == Decimal(175)
    # 121h: 120h a 1,75 + 1h a 2,00
    assert payout_gross(Decimal(121 * 60), rate, RULES.payout_tiers) == Decimal(120 * 175 + 200)
    assert payout_gross(Decimal(-300), rate, RULES.payout_tiers) == 0


def test_hour_values_for_off_days():
    rows = hour_values(RULES, Decimal(100), Decimal("0.2"), Decimal("0.725"))
    off_day = next(r for r in rows if r.label.startswith("Domingo") and "até" in r.label)
    assert off_day.gross == Decimal(100) * Decimal("1.75") * Decimal("1.4")
    assert round(off_day.over_normal_pct) == 145
