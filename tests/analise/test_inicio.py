from datetime import date
from decimal import Decimal as D

from financas.analise.inicio.domain import DailySpend, period_of, spent_in

PAYDAYS = [date(2027, 1, 15), date(2027, 2, 12), date(2027, 3, 15)]


def test_period_runs_from_advance_to_the_day_before_the_next():
    p = period_of(date(2027, 2, 20), PAYDAYS)
    assert (p.start, p.end, p.upcoming) == (date(2027, 2, 12), date(2027, 3, 14), False)


def test_before_the_plan_starts_the_first_period_is_upcoming():
    p = period_of(date(2027, 1, 10), PAYDAYS)
    assert (p.start, p.end, p.upcoming) == (date(2027, 1, 15), date(2027, 2, 11), True)


def test_spent_counts_only_until_the_last_day_read():
    p = period_of(date(2027, 1, 20), PAYDAYS)
    spends = [
        DailySpend(date(2027, 1, 16), D(50)),
        DailySpend(date(2027, 1, 19), D(30)),
        DailySpend(date(2027, 1, 14), D(99)),
    ]
    assert spent_in(p, spends, date(2027, 1, 18)) == (D(50), date(2027, 1, 18))
