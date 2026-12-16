from decimal import Decimal as D

import pytest

from financas.gastos.beneficios.domain import build_benefit, destinations


def test_transfer_rules():
    assert destinations("refeicao") == ["alimentacao"]
    assert destinations("alimentacao") == ["refeicao"]
    assert "livre" not in {d for c in ("refeicao", "home_office", "farmacia", "alimentacao") for d in destinations(c)}
    assert set(destinations("livre")) == {
        "refeicao", "alimentacao", "home_office", "mobilidade", "cultura", "educacao", "farmacia",
    }  # fmt: skip
    assert set(destinations("mobilidade")) == {"home_office", "cultura", "educacao", "farmacia"}


def test_benefit_totals_and_order():
    b = build_benefit("Cartão", {"refeicao": D(500), "mobilidade": D(100)})
    assert b.total == D(600)
    assert [c.id for c in b.categories[:2]] == ["refeicao", "mobilidade"]
    assert len(b.categories) == 8


def test_no_credit_or_unknown_category():
    assert build_benefit("Cartão", {}) is None
    with pytest.raises(ValueError, match="desconhecida"):
        build_benefit("Cartão", {"academia": D(10)})


# -- dia do crédito ----------------------------------------------------------------------

from datetime import date  # noqa: E402

from financas.core.calendar import BrazilCalendar  # noqa: E402
from financas.gastos.beneficios.domain import build_fixed, credit_day, month_uses, next_credit  # noqa: E402

CAL = BrazilCalendar()


def test_credit_falls_on_last_business_day_or_friday_before_a_monday():
    assert credit_day(2026, 12, CAL) == date(2026, 12, 31)  # quinta
    assert credit_day(2027, 1, CAL) == date(2027, 1, 29)  # 31 é domingo: sexta 29
    assert credit_day(2027, 5, CAL) == date(2027, 5, 28)  # 31/05/2027 é segunda: sexta 28
    assert next_credit(date(2027, 1, 30), CAL) == date(2027, 2, 26)


def test_fixed_paid_with_the_card_monthly_value_and_next_due():
    internet, remedio = build_fixed(
        [("Internet", "home_office", D("100"), 1, 1, None), ("Remédio", "farmacia", D("201"), 2, None, None)]
    )
    assert (internet.label, internet.monthly) == ("Home office", D("100.00"))
    assert internet.next_due(date(2026, 12, 14), CAL) == date(2027, 1, 4)  # 01/01 feriado, 02 e 03 fim de semana
    assert internet.next_due(date(2027, 3, 1), CAL) == date(2027, 3, 1)
    assert (remedio.monthly, remedio.next_due(date(2026, 12, 14), CAL)) == (D("100.50"), None)
    with pytest.raises(ValueError, match="desconhecida"):
        build_fixed([("Academia", "esporte", D(1), 1, None, None)])


def test_months_keep_each_category_apart():
    benefit = build_benefit("Cartão", {"refeicao": D(1000), "home_office": D(300), "mobilidade": D(100)})
    fixed = build_fixed(
        [("Internet", "home_office", D(100), 1, 1, None), ("Remédio", "farmacia", D(200), 2, None, "2027-01")]
    )
    jan, feb = month_uses(benefit, fixed, "2027-01", 2, CAL)
    assert jan.credit_day == date(2026, 12, 31)
    left = {x.id: x.left for x in jan.slots}
    assert left == {"refeicao": D(1000), "home_office": D(200), "mobilidade": D(100), "farmacia": D(-200)}
    farmacia = next(x for x in jan.slots if x.id == "farmacia")
    assert set(farmacia.sources) == {"Home office", "Mobilidade", "Cultura", "Educação", "Livre"}
    assert {x.id: x.left for x in feb.slots}["farmacia"] == 0
    assert jan.left == D(1100)
