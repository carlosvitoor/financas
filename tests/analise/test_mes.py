"""Mês atual: só o que é do mês, contado pela data de hoje (dados sintéticos, sem PDFs)."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from conftest import make_client
from financas.analise.mes import service
from financas.analise.mes.service import AT_LEAST, COMING, ENTRADA, ESTIMATED, HAPPENED, PLANNED, SAIDA
from financas.core.calendar import BrazilCalendar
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
               last_day=date(2026, 11, 9), history=(D("1200"), D(0)), hidden=False, known=(),
               payers=(("conta:IMOBILIARIA EXEMPLO", "Imobiliária", "Conta corrente"),))  # fmt: skip
    stream = _ns(name="Streaming", category="Assinaturas", origins=("Cartão Roxo",), monthly=D("20"),
                 last_day=date(2026, 11, 20), history=(D("20"), D(0)), hidden=False, known=())  # fmt: skip
    fixed = _ns(months=["2026-11", "2026-12"], items=[rent, stream], parcels=[])
    monkeypatch.setattr(service, "fixed_expenses", lambda ctx, today: fixed)
    azul = _ns(card="azul", bank="Azul", due=date(2026, 12, 1), closing=date(2026, 11, 24), total=D("3000"),
               next_installments=D("100"))  # fmt: skip
    roxo = _ns(card="roxo", bank="Roxo", due=date(2026, 11, 26), closing=date(2026, 11, 19), total=D("400"),
               next_installments=D("150"))  # fmt: skip
    monkeypatch.setattr(service, "load_cards", lambda ctx: _ns(statements=[azul, roxo]))
    monkeypatch.setattr(service, "sale_releases", lambda ctx: [])
    monkeypatch.setattr(service, "resale_payments", lambda ctx: [])
    monkeypatch.setattr(service, "cash_now", lambda ctx, today: _ns(open_bills=[]))
    return loaded


def test_resale_registered_after_the_statement_counts_by_date(fake, monkeypatch):
    payments = [
        _ns(day=date(2026, 11, 26), kind="venda", amount=D("60"), who="Ana Lima"),  # extrato já cobre
        _ns(day=date(2026, 12, 2), kind="venda", amount=D("80"), who="Ana Lima"),
        _ns(day=date(2026, 12, 10), kind="pedido", amount=D("200"), who="Loja Exemplo"),
    ]
    monkeypatch.setattr(service, "resale_payments", lambda ctx: payments)
    v = service.build(None, TODAY)
    got = [(e.day, e.direction, e.amount, e.status) for e in v.events if e.kind == "revenda"]
    assert got == [(date(2026, 12, 2), ENTRADA, D("80"), ESTIMATED), (date(2026, 12, 10), SAIDA, D("200"), PLANNED)]


def test_mercado_livre_sale_shows_on_release_day_until_the_statement_covers_it(fake, monkeypatch):
    sold = date(2026, 11, 20)
    releases = [
        _ns(day=date(2026, 11, 25), label="1x Jogo", amount=D("90"), sold_on=sold),  # extrato já cobre: vale ele
        _ns(day=date(2026, 12, 2), label="1x Controle", amount=D("300"), sold_on=sold),
        _ns(day=date(2026, 12, 20), label="1x Console", amount=D("1200"), sold_on=sold),
        _ns(day=date(2027, 1, 4), label="1x Cabo", amount=D("40"), sold_on=sold),  # outro mês
    ]
    monkeypatch.setattr(service, "sale_releases", lambda ctx: releases)
    v = service.build(None, TODAY)
    ml = [(e.day, e.amount, e.status, e.kind) for e in v.events if e.kind == "mercado_livre"]
    assert ml == [
        (date(2026, 12, 2), D("300"), ESTIMATED, "mercado_livre"),  # data passou, extrato ainda não chegou
        (date(2026, 12, 20), D("1200"), PLANNED, "mercado_livre"),
    ]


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
        "Resgate R$ 1.200,00 do cofrinho até 09/12",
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


def test_known_bill_replaces_the_session_estimate(fake, monkeypatch):
    """Terapia por sessão: a estimativa contaria 4 sessões, mas você informou a cobrança real (3 sessões)."""
    therapy = _ns(name="Terapia", category="Saúde", origins=("Conta corrente",), monthly=D("736.67"),
                  last_day=date(2026, 11, 10), history=(D("850"), D(0)), hidden=False,
                  known=(("2026-12", D("510")),), payers=(("conta:CLINICA EXEMPLO", "Clínica Exemplo", "Conta corrente"),))  # fmt: skip
    service.fixed_expenses(None, TODAY).items.append(therapy)
    monkeypatch.setattr(service._Builder, "__init__", _with_weekly(service._Builder.__init__, {"Terapia": D("170")}))
    v = service.build(None, TODAY)
    assert [(e.day.day, e.amount, e.detail) for e in v.events if e.label == "Terapia"] == [
        (10, D("510"), "valor da cobrança que você informou; o extrato confirma")
    ]


def _with_weekly(init, weekly):
    def wrapped(self, *args, **kwargs):
        init(self, *args, **kwargs)
        self.weekly = weekly

    return wrapped


def test_future_month_shows_only_what_is_contracted(fake, monkeypatch):
    """Fevereiro ainda vai chegar: salário-base, contas fixas e as faturas com as parcelas já compradas;
    sem saldo, e a hora extra já batida que cai na folha do mês."""
    basis = _ns(advance=D("1500"), folha_net=lambda gross=D(0): D("2500") + gross / 2)
    report = _ns(entries=[], basis=basis)
    monkeypatch.setattr(service, "salary_service_with", lambda ctx, bank_projection: _ns(report=lambda year: report))
    pay = _ns(pay_date=date(2027, 2, 27), gross=200)
    monkeypatch.setattr(service, "bank_hours_service", lambda ctx, projection: _ns(report=lambda: _ns(payments=[pay])))
    shoes = _ns(name="Tênis", origin="Cartão Azul", amount=D("100"), ends="2027-02")
    tv = _ns(name="TV", origin="Cartão Azul", amount=D("300"), ends="2027-05")
    service.fixed_expenses(None, TODAY).parcels.extend([shoes, tv])

    assert service.months(None, TODAY) == ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"]
    ctx = _ns(
        calendar=BrazilCalendar(),
        settings=_ns(payroll=_ns(december_payday=30)),
        preferences=lambda: _ns(sessoes_semanais={}),
    )
    v = service.build(ctx, TODAY, date(2027, 2, 1))
    assert (v.future, v.balance_by_day, v.start_balance) == (True, [], None)
    events = [(e.day.day, e.label, e.amount, e.status) for e in v.events]
    assert events == [
        (1, "Fatura Azul", D("400"), AT_LEAST),
        (9, "Aluguel", D("1200"), PLANNED),
        (15, "Adiantamento", D("1500"), PLANNED),
        (26, "Folha", D("2500"), PLANNED),  # último dia útil: 28/02/2027 é domingo
        (26, "Fatura Roxo", D("20"), AT_LEAST),  # só a assinatura: nenhuma parcela no Roxo
        (27, "Hora extra (banco de horas)", D("100"), PLANNED),
    ]
    # fatura aberta já paga adiantado: vale só o que ainda cai, o mesmo valor do Início e do Plano
    paid = _ns(bank="Azul", due=date(2027, 2, 1), certain=D("11"))
    monkeypatch.setattr(service, "cash_now", lambda ctx, today: _ns(open_bills=[paid]))
    again = service.build(ctx, TODAY, date(2027, 2, 1))
    assert [e.amount for e in again.events if e.label == "Fatura Azul"] == [D("11")]
    titles = [i.title for i in v.insights]
    assert titles[0] == "Última parcela de 1 compra(s): o cartão alivia R$ 100,00 no mês seguinte"


def test_month_api_navigates_and_falls_back_to_today(tmp_path):
    client = make_client(tmp_path)
    today = date.today()
    body = client.get("/api/mes/resumo", params={"mes": "1999-01"}).json()
    assert body["month"] == f"{today:%Y-%m}"
    assert body["months"][0] == min("2026-12", f"{today:%Y-%m}")
    assert client.get("/api/mes/resumo", params={"mes": "abc"}).status_code == 422
