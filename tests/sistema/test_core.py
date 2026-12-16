from datetime import date

from financas.core.calendar import BrazilCalendar, easter_sunday
from financas.core.payroll import payday


def test_easter_known_dates():
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert easter_sunday(2027) == date(2027, 3, 28)


def test_movable_and_fixed_holidays(calendar):
    assert calendar.is_holiday(date(2026, 2, 17))  # terça de Carnaval
    assert calendar.is_holiday(date(2027, 2, 9))
    assert calendar.is_holiday(date(2027, 3, 26))  # Sexta-feira Santa
    assert calendar.is_holiday(date(2026, 11, 20))  # Consciência Negra
    assert not calendar.is_holiday(date(2026, 11, 19))


def test_corpus_christi_is_opt_in():
    assert not BrazilCalendar().is_holiday(date(2027, 5, 27))
    assert BrazilCalendar(corpus_christi=True).is_holiday(date(2027, 5, 27))


def test_extra_holidays_and_business_days():
    cal = BrazilCalendar(extra_holidays=[date(2026, 11, 19)])
    assert cal.is_holiday(date(2026, 11, 19))
    assert not cal.is_business_day(date(2026, 11, 21))  # sábado
    assert cal.is_business_day(date(2026, 11, 18))


def test_payday_is_last_business_day(calendar):
    assert payday(2026, 11, calendar) == date(2026, 11, 30)
    assert payday(2026, 10, calendar) == date(2026, 10, 30)  # dia 31 é sábado
    assert payday(2026, 2, calendar) == date(2026, 2, 27)
    assert payday(2027, 1, calendar) == date(2027, 1, 29)


def test_december_payday_is_capped(calendar):
    assert payday(2026, 12, calendar) == date(2026, 12, 30)


def test_readers_are_discovered_by_folder():
    """Cada tipo de documento acha seus leitores sozinho; um banco/empresa novo é só um arquivo a mais."""
    from financas.gastos.cartoes.readers import READERS as CARTOES
    from financas.gastos.conta.readers import READERS as CONTA
    from financas.trabalho.banco_horas.infra.readers import READERS as PONTO
    from financas.trabalho.holerites.readers import READERS as HOLERITES

    assert [r.id for r in CARTOES.all()] == ["itau", "nubank"]
    assert [r.id for r in CONTA.all()] == ["itau"]
    assert [r.id for r in HOLERITES.all()] == ["recibo_portal_rh"]
    assert [r.id for r in PONTO.all()] == ["planilha_entradas"]
    for reader in CARTOES.all():
        assert {"bank", "payment_in_account", "name_in_account"} <= set(reader.meta)


def test_unknown_document_explains_what_is_supported(tmp_path):
    import pytest

    from financas.core.errors import InvalidFileError
    from financas.core.readers import Reader, Readers

    readers = Readers("fatura de cartão", "financas.gastos.cartoes.readers", sample=lambda p: "qualquer coisa")
    assert readers.read_if_known(tmp_path / "x.pdf") is None
    with pytest.raises(InvalidFileError, match="Itaú, Nubank"):
        readers.read(tmp_path / "x.pdf")
    assert isinstance(readers.all()[0], Reader)


def test_months_math():
    from datetime import date

    from financas.core.months import add, clamp, gap, month_start, same_day_next_month, shift, span

    assert shift("2026-12", 1) == "2027-01"
    assert shift("2027-01", -1) == "2026-12"
    assert gap("2026-11", "2027-01") == 2
    assert span("2026-11", "2027-02") == ["2026-11", "2026-12", "2027-01", "2027-02"]
    assert clamp(2027, 2, 31) == date(2027, 2, 28)
    assert same_day_next_month(date(2027, 1, 31)) == date(2027, 2, 28)
    assert month_start(date(2026, 12, 20), 1) == date(2027, 1, 1)
    assert add(date(2026, 12, 21), 2) == date(2027, 2, 21)


def test_money_format():
    from decimal import Decimal

    from financas.core.money import brl, brl_number, to_float

    assert brl(Decimal("1234.5")) == "R$ 1.234,50"
    assert brl_number(-12) == "-12,00"
    assert to_float(Decimal("1.005")) == 1.0
    assert to_float(None) is None
