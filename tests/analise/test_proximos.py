"""Próximos meses: só o que já está contratado, até a última parcela (dados sintéticos, sem PDFs)."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

from conftest import make_client
from financas.analise.proximos import service

TODAY = date(2026, 12, 3)


def _ns(**kw):
    return SimpleNamespace(**kw)


def _parcel(name, amount, ends):
    return _ns(name=name, amount=D(amount), ends=ends, remaining_total=D(amount) * 2)


def test_next_months_show_what_is_committed_what_is_left_and_when_it_eases(monkeypatch):
    parcels = [_parcel("Celular", "100", "2027-02"), _parcel("Fone", "50", "2027-01")]
    rent = _ns(hidden=False, origins=("Conta corrente",), monthly=D("1000"))
    stream = _ns(hidden=False, origins=("Cartão Roxo",), monthly=D("20"))
    monkeypatch.setattr(service, "fixed_expenses", lambda ctx, today: _ns(items=[rent, stream], parcels=parcels))
    basis = _ns(advance=D("2000"), folha_net=lambda extra=D(0): D("3000") + extra * D("0.5"))
    monkeypatch.setattr(service, "salary_service_with", lambda ctx, bank_projection: _ns(
        report=lambda year: _ns(basis=basis)))  # fmt: skip
    payments = [_ns(pay_date=date(2027, 2, 26), gross=D("1600")), _ns(pay_date=date(2026, 10, 30), gross=D("900"))]
    monkeypatch.setattr(service, "bank_hours_service", lambda ctx, projection: _ns(
        report=lambda: _ns(payments=payments)))  # fmt: skip
    cards = [_ns(due=date(2026, 11, 1), total=D("400")), _ns(due=date(2026, 12, 1), total=D("3000"))]
    monkeypatch.setattr(service, "load_cards", lambda ctx: _ns(statements=cards))

    v = service.build(None, TODAY)

    assert [(m.month, m.salary, m.extra, m.fixed, m.cards, m.ending, m.free) for m in v.months] == [
        ("2027-01", D("5000"), D(0), D("1000"), D("170"), ("Fone",), D("3830")),
        ("2027-02", D("5000"), D("800"), D("1000"), D("120"), ("Celular",), D("4680")),
    ]  # até a última parcela; sem saldo acumulado (compras novas no cartão não são conhecidas)
    assert v.card_average == D("1700")  # faturas de nov (400) e dez (3.000)
    assert v.owed == D("300")
    titles = [i.title for i in v.insights]
    assert titles[0] == "O cartão cabe no que sobra"
    assert "Em 02/2027 o cartão alivia R$ 50,00 por mês" in titles
    assert "Hora extra já confirmada" in titles


def test_next_months_screen_opens_without_data(tmp_path):
    body = make_client(tmp_path).get("/api/proximos/resumo").json()
    assert body["months"] == []
