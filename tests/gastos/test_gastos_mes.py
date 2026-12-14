from datetime import date
from decimal import Decimal as D

from financas.gastos.resumo.domain import Out, build_months


def test_month_by_group_and_comparison_only_with_complete_months():
    outs = [
        Out(date(2027, 1, 5), "Alimentação", "Mercado", D(100)),
        Out(date(2027, 1, 20), "Alimentação", "Delivery", D(50)),
        Out(date(2027, 2, 3), "Alimentação", "Mercado", D(80)),
        Out(date(2027, 2, 4), "Lazer", "Livros", D(30)),
    ]
    jan, feb = build_months(outs, date(2027, 1, 1), date(2027, 2, 10))
    assert (jan.total, jan.complete, feb.complete, feb.read_until) == (D(150), True, False, date(2027, 2, 10))
    food = feb.groups[0]
    assert (food.name, food.total, food.previous) == ("Alimentação", D(80), D(150))
    assert [c.name for c in jan.groups[0].categories] == ["Mercado", "Delivery"]


def test_first_month_started_in_the_middle_is_not_complete():
    (m,) = build_months([Out(date(2027, 1, 20), "Lazer", "Livros", D(10))], date(2027, 1, 11), date(2027, 1, 31))
    assert not m.complete
