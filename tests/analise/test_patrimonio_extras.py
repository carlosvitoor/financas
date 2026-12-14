from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import financas.mercado_livre.api as ml_api
import financas.trabalho.api as trabalho_api
from financas.analise.patrimonio.cycles import Pay
from financas.analise.patrimonio.events import extra_income_events


def test_extras_bring_next_year_overtime_and_mercado_livre_releases(monkeypatch):
    basis = SimpleNamespace(folha_net=lambda gross=D(0): D("3000") + gross / 2)
    monkeypatch.setattr(
        trabalho_api,
        "salary_service_with",
        lambda ctx, bank_projection: SimpleNamespace(report=lambda year: SimpleNamespace(basis=basis)),
    )
    payments = [
        SimpleNamespace(pay_date=date(2026, 12, 30), gross=D("600")),  # ano dos holerites: já vem em salary_events
        SimpleNamespace(pay_date=date(2027, 2, 26), gross=D("8000")),
    ]
    monkeypatch.setattr(
        trabalho_api,
        "bank_hours_service",
        lambda ctx, projection: SimpleNamespace(report=lambda: SimpleNamespace(payments=payments)),
    )
    releases = [
        SimpleNamespace(day=date(2026, 12, 1), label="1x Jogo", amount=D("90")),  # antes do último extrato
        SimpleNamespace(day=date(2027, 1, 4), label="1x Controle", amount=D("1200")),
    ]
    monkeypatch.setattr(ml_api, "sale_releases", lambda ctx: releases)

    events = extra_income_events(None, date(2026, 12, 3), date(2027, 4, 20))
    assert [(e.day, e.label, e.amount, e.pay) for e in events] == [
        (date(2027, 2, 26), "Hora extra (banco de horas)", D("4000"), Pay.EXTRA),
        (date(2027, 1, 4), "Mercado Livre", D("1200"), Pay.EXTRA),
    ]
