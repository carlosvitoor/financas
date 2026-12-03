"""Mês atual: só o que é do mês, contado pela data de hoje (dados sintéticos, sem PDFs)."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from conftest import make_client
from financas.analise.mes import service
from financas.analise.mes.service import AT_LEAST, COMING, ENTRADA, ESTIMATED, HAPPENED, PLANNED, SAIDA
from financas.gastos.conta.models import AccountStatement, Entry

TODAY = date(2026, 12, 3)


def _ns(**kw):
    return SimpleNamespace(**kw)


def _salary(*entries):
    report = _ns(
        entries=[
            _ns(day=d, net=D(v), projected=True, label=label, detail="", category=_ns(value="salario"))
            for d, v, label in entries
        ]
    )
    return lambda ctx, bank_projection: _ns(report=lambda year: report)


@pytest.fixture
def fake(monkeypatch):
    statement = AccountStatement(
        "Banco", "FULANO", "0/0", date(2026, 11, 1), date(2026, 11, 27), None, D("500"), D("1000")
    )
    future = [Entry(date(2026, 11, 30), "FUTURO", "SALARIO", D("2000"))]
    loaded = _ns(statements=[statement], problems=[], future=future)
    monkeypatch.setattr(service, "load_account", lambda ctx: (loaded, _ns(moves=[], last_day=date(2026, 11, 27))))
    monkeypatch.setattr(
        service,
        "salary_service_with",
        _salary((date(2026, 12, 15), "1500", "Adiantamento"), (date(2026, 12, 30), "2500", "Folha")),
    )
    rent = _ns(name="Aluguel", category="Moradia", origins=("Conta corrente",), monthly=D("1200"),
               last_day=date(2026, 11, 9), history=(D("1200"), D(0)), hidden=False,
               payers=(("conta:IMOBILIARIA EXEMPLO", "Imobiliária", "Conta corrente"),))  # fmt: skip
    stream = _ns(name="Streaming", category="Assinaturas", origins=("Cartão Roxo",), monthly=D("20"),
                 last_day=date(2026, 11, 20), history=(D("20"), D(0)), hidden=False)  # fmt: skip
    fixed = _ns(months=["2026-11", "2026-12"], items=[rent, stream], parcels=[])
    monkeypatch.setattr(service, "fixed_expenses", lambda ctx, today: fixed)
    azul = _ns(card="azul", bank="Azul", due=date(2026, 12, 1), closing=date(2026, 11, 24), total=D("3000"),
               next_installments=D("100"))  # fmt: skip
    roxo = _ns(card="roxo", bank="Roxo", due=date(2026, 11, 26), closing=date(2026, 11, 19), total=D("400"),
               next_installments=D("150"))  # fmt: skip
    monkeypatch.setattr(service, "load_cards", lambda ctx: _ns(statements=[azul, roxo]))
    return loaded


def test_what_passed_counts_as_done_and_only_this_month_shows(fake):
    v = service.build(None, TODAY)
    events = [(e.day.day, e.direction, e.label, e.amount, e.status) for e in v.events]
    assert events == [
        (1, SAIDA, "Fatura Azul", D("3000"), ESTIMATED),
        (9, SAIDA, "Aluguel", D("1200"), PLANNED),
        (15, ENTRADA, "Adiantamento", D("1500"), PLANNED),
        (26, SAIDA, "Fatura Roxo", D("150"), AT_LEAST),
        (30, ENTRADA, "Folha", D("2500"), PLANNED),
    ]
    assert v.start_balance == D("3000")
    balance = dict(v.balance_by_day)
    assert (balance[date(2026, 12, 1)], balance[date(2026, 12, 9)], balance[date(2026, 12, 31)]) == (
        D("0"),
        D("-1200"),
        D("2650"),
    )
    assert (v.total(ENTRADA, HAPPENED), v.total(SAIDA, HAPPENED)) == (D("0"), D("3000"))
    assert (v.total(ENTRADA, COMING), v.total(SAIDA, COMING)) == (D("4000"), D("1350"))
    assert v.card_subscriptions == 1
    assert [i.title for i in v.insights] == [
        "Conta negativa de 09/12 a 14/12",
        "Nos próximos 7 dias você paga R$ 1.200,00",
        "Próxima entrada: R$ 1.500,00 em 15/12",
    ]


def test_salary_announced_by_the_bank_is_not_counted_twice(fake):
    fake.future = [Entry(date(2026, 12, 30), "FUTURO", "SALARIO", D("2600"))]
    v = service.build(None, TODAY)
    assert [(e.label, e.amount) for e in v.events if e.day == date(2026, 12, 30)] == [("Salario", D("2600"))]


def test_month_screen_opens_without_account_data(tmp_path):
    body = make_client(tmp_path).get("/api/mes/resumo").json()
    assert body["balance"] == []
    assert "Sem extrato da conta: não dá para calcular o saldo." in body["warnings"]


def test_bill_scheduled_at_the_bank_replaces_the_fixed_estimate(fake):
    """O banco já agendou o boleto do aluguel para o dia 7: vale a data e o valor dele (sem contar duas vezes)."""
    fake.future = [Entry(date(2026, 12, 7), "FUTURO", "PAGAMENTO DE BOLETO IMOBILIARIA EXEMPLO", D("-1210"))]
    v = service.build(None, TODAY)
    rent = [
        (e.day.day, e.label, e.amount, e.detail, e.bill) for e in v.events if e.direction == SAIDA and e.day.day > 3
    ]
    assert rent[0] == (7, "Aluguel", D("1210"), "agendado no banco", True)
    assert [e.label for e in v.events].count("Aluguel") == 1
