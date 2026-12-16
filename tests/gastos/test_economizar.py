from datetime import date
from decimal import Decimal as D

from financas.gastos.economizar.domain import Source, Spend, build_report, build_watches

WATCHES = build_watches([("Loja Exemplo", ["LOJAEXEMPLO", "LOJA EXEMPLO"], []), ("Corridas", [], ["Uber"])])


def test_each_place_is_summed_by_month_and_apart():
    card = Source(
        (
            Spend(date(2026, 10, 12), "Conveniência", "LOJAEXEMPLO Loja Exemplo", D(20)),
            Spend(date(2026, 10, 20), "Conveniência", "Loja-Exemplo SP", D(10)),
            Spend(date(2026, 11, 3), "Uber", "UBER TRIP", D(30)),
            Spend(date(2026, 11, 3), "Mercado", "Outro Mercado", D(99)),
        ),
        date(2026, 11, 30),
    )
    r = build_report(WATCHES, [card], date(2026, 10, 1))
    shop, rides = r.places
    assert [(m.competence, m.total, m.count) for m in shop.months] == [("2026-10", D(30), 2), ("2026-11", D(0), 0)]
    assert (shop.ticket, rides.total) == (D("15.00"), D(30))
    assert not shop.months[0].partial
    assert r.total_pace == shop.pace + rides.pace


def test_period_stops_where_the_first_source_stops():
    card = Source((Spend(date(2026, 11, 25), "Uber", "UBER", D(50)),), date(2026, 11, 30))
    bank = Source((Spend(date(2026, 11, 2), "Uber", "UBER", D(10)),), date(2026, 11, 20))
    r = build_report(WATCHES, [card, bank], date(2026, 11, 1))
    assert r.until == date(2026, 11, 20)
    rides = r.places[1]
    assert (rides.total, rides.months[0].partial) == (D(10), True)  # o do dia 25 ainda não tem a conta lida junto
