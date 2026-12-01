"""Negócios e Extrato explicado sobre uma conta sintética: o que entra, o que sai e o saldo do período."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from financas.analise.extrato import service as extrato
from financas.analise.extrato.service import UNEXPLAINED
from financas.analise.negocios import service as negocios
from financas.gastos.conta.analysis import Account
from financas.gastos.conta.classify import classify
from financas.gastos.conta.models import AccountStatement, Entry

HOLDER = "JOAO EXEMPLO DA SILVA"
RULES = {
    "entrada": {"DIEGO EXEMPLO ALVES": "Compradores"},
    "saida": {"MARIA EXEMPLO SOUZA": "Fornecedor"},
}


def e(day, kind, description, amount):
    return Entry(date.fromisoformat(day), kind, description, D(amount))


ENTRIES = [
    e("2026-10-02", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "300.00"),  # comprador (regra sua)
    e("2026-10-05", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-120.00"),  # fornecedor (regra sua)
    e("2026-10-20", "PIX RECEBIDO", "BRUNO EXEMPLO LIMA", "80.00"),  # Pix recebido sem negócio
    e("2026-11-03", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "200.00"),
    e("2026-11-05", "PIX ENVIADO", "CARLA EXEMPLO NUNES", "-50.00"),  # Pix para pessoa sem negócio
    e("2026-11-09", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1000.00"),
    e("2025-12-30", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "999.00"),  # outro ano: fica de fora
]


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    """Contexto cuja conta é a sintética acima (sem ler PDF), com um negócio cadastrado."""
    entries = sorted(ENTRIES, key=lambda x: x.day)
    moves = classify(entries, RULES, HOLDER)
    statement = AccountStatement(
        "itau", HOLDER, "0001/12345-6", date(2025, 12, 1), date(2026, 11, 30), None, D("1000.00"), None, entries
    )
    loaded = SimpleNamespace(statements=[statement], entries=entries, problems=["aviso de leitura"])
    account = Account(moves, sorted({m.month for m in moves}), date(2026, 11, 30), [])
    for module in (extrato, negocios):
        monkeypatch.setattr(module, "load_account", lambda _ctx: (loaded, account))
    (tmp_path / "negocios.json").write_text(
        '[{"nome": "Revenda", "entrada": "Compradores", "saida": "Fornecedor"}]', encoding="utf-8"
    )
    return SimpleNamespace(settings=SimpleNamespace(sources=SimpleNamespace(conta=tmp_path)))


def test_business_report_from_the_account(ctx):
    [report], problems = negocios.build(ctx, 2026)
    assert problems == ["aviso de leitura"]
    assert report.months == {"2026-10": (D("300.00"), D("120.00")), "2026-11": (D("200.00"), D("0"))}
    assert [(p.name, p.count, p.total) for p in report.buyers] == [("Diego Exemplo Alves", 2, D("500.00"))]
    assert [(p.name, p.total) for p in report.suppliers] == [("Maria Exemplo Souza", D("120.00"))]
    assert [p.name for p in report.buyer_candidates] == ["Bruno Exemplo Lima"]
    assert [p.name for p in report.supplier_candidates] == ["Carla Exemplo Nunes"]


def test_business_report_without_statements(ctx, monkeypatch):
    monkeypatch.setattr(negocios, "load_account", lambda _ctx: (SimpleNamespace(problems=["sem extrato"]), None))
    assert negocios.build(ctx, 2026) == ([], ["sem extrato"])


def test_statement_explained_for_the_year(ctx):
    report = extrato.build(ctx, 2026)
    assert report.months_available == ["2026-10", "2026-11"]
    assert report.month is None
    # saldo: 1000 + 999 (dez/2025) = 1999 no começo de 2026; o ano soma +300 -120 +80 +200 -50 -1000 = -590
    assert (report.opening, report.opening_day) == (D("1999.00"), date(2025, 12, 31))
    assert (report.closing, report.closing_day) == (D("1409.00"), date(2026, 11, 30))
    unexplained = {(d, name): (total, count) for (_k, d, name, _c, total, count, _day) in report.pending}
    assert unexplained == {
        ("entrada", "Bruno Exemplo Lima"): (D("80.00"), 1),
        ("saida", "Carla Exemplo Nunes"): (D("50.00"), 1),
    }
    assert report.rows[-1].label == UNEXPLAINED  # o que falta explicar fica por último
    assert report.months == [
        ("2026-10", D("380.00"), D("120.00"), D("80.00")),
        ("2026-11", D("200.00"), D("1050.00"), D("50.00")),
    ]


def test_statement_explained_for_one_month(ctx):
    report = extrato.build(ctx, 2026, "2026-10")
    assert report.month == "2026-10"
    assert (report.opening_day, report.closing_day) == (date(2026, 9, 30), date(2026, 10, 31))
    assert (report.opening, report.closing) == (D("1999.00"), D("2259.00"))
    assert sum(r.total for r in report.rows) == D("500.00")


def test_unknown_month_falls_back_to_the_whole_year(ctx):
    assert extrato.build(ctx, 2026, "2026-03").month is None
