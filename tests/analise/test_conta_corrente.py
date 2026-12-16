"""Conta corrente: só o que nenhuma outra tela explica, por assunto, comparado com o mês anterior."""

from datetime import date
from decimal import Decimal as D

from conftest import make_client
from financas.analise.conta.domain import (
    CARDS,
    FIXED,
    ML,
    RESALE,
    SALARY,
    THERAPY,
    Sources,
    build,
    move_id,
)
from financas.gastos.api import ENTRADA, IGNORE, SAIDA, Movement, Tag
from financas.gastos.conta.models import Entry
from financas.revenda.api import ORDER, SALE, ResalePayment


def mv(day, kind, name, amount, category, group="", tag=Tag.NONE):
    amount = D(amount)
    return Movement(
        Entry(date.fromisoformat(day), kind, name, amount),
        name.upper(),
        name,
        ENTRADA if amount > 0 else SAIDA,
        category,
        "automática",
        "",
        group=group,
        tag=tag,
    )


def month_name(key):
    return {"2026-12": "dezembro", "2027-01": "janeiro"}[key]


def sources(**kw):
    base = {"fixed_keys": set(), "payments": [], "marked": set(), "statement_until": None}
    return Sources(**{**base, **kw})


def test_only_what_no_other_screen_explains():
    moves = [
        mv("2026-12-02", "PAGAMENTO DE FATURA", "Itaú", "-3000", IGNORE, tag=Tag.CARD_BILL),
        mv("2026-12-05", "SALÁRIO", "Empresa", "5000", IGNORE, tag=Tag.SALARY),
        mv("2026-12-06", "PIX ENVIADO", "Loja Importados", "-900", "Estoque Mercado Livre", "Negócios"),
        mv("2026-12-07", "PAGAMENTO DE PIX QR CODE", "Quintoandar", "-1500", "Aluguel", "Moradia"),
        mv("2026-12-02", "PIX RECEBIDO", "ANA BEATRIZ DE EXEMPLO", "410", "Compradores", "Negócios"),
        mv("2026-12-04", "PIX ENVIADO", "FABIO FORNECEDOR ME", "-530", "Fornecedores", "Negócios"),
        mv("2026-12-03", "PIX ENVIADO", "Outra conta sua", "-250", IGNORE, tag=Tag.OWN_TRANSFER),
        mv("2026-12-02", "PIX ENVIADO", "Bruno Terapeuta", "-180", "Redução de danos", "Saúde"),
        mv("2026-12-01", "PIX RECEBIDO", "Carla Mae", "280", "Ajuda de custo (terapia)", "Família"),
        mv("2026-12-09", "PIX ENVIADO", "FABIO FORNECEDOR ME", "-180", "Redução de danos", "Saúde"),
        mv("2026-12-10", "PIX RECEBIDO", "Tio Joao", "100", "Presentes", "Família"),
    ]
    payments = [
        ResalePayment(date(2026, 12, 1), SALE, D(410), "Ana Exemplo"),  # um dia antes do Pix: ainda casa
        ResalePayment(date(2026, 12, 4), ORDER, D(530), "Fábio", ("FABIO FORNECEDOR",)),
    ]
    r = build(
        moves,
        ["2026-12"],
        "2026-12",
        sources(fixed_keys={"QUINTOANDAR"}, payments=payments, statement_until=date(2026, 12, 7)),
        month_name,
    )
    # o Pix de R$ 180 ao fornecedor não tem pedido registrado: compra sua, fica aqui
    assert [(s.name, s.value, len(s.lines)) for s in r.out_subjects] == [("Saúde", D(360), 2)]
    assert [(s.name, s.value) for s in r.in_subjects] == [("Família", D(100))]
    assert r.elsewhere_out == {CARDS: D(3000), ML: D(900), FIXED: D(1500), RESALE: D(530)}
    assert r.elsewhere_in == {SALARY: D(5000), RESALE: D(410), THERAPY: D(280)}
    assert (r.totals.went_out, r.totals.came_in, r.totals.pix_out, r.totals.debits) == (D(360), D(100), D(360), 0)
    assert [(p.name, p.sent, p.received) for p in r.people] == [
        ("Bruno Terapeuta", D(180), 0),
        ("FABIO FORNECEDOR ME", D(180), 0),
        ("Tio Joao", 0, D(100)),
    ]
    assert r.previous_month is None  # dezembro é o primeiro mês: nada para comparar
    assert r.changes == []
    assert r.out_subjects[0].previous is None


def test_sale_needs_same_value_to_match():
    pix = mv("2026-12-02", "PIX RECEBIDO", "ANA BEATRIZ DE EXEMPLO", "400", "Compradores", "Negócios")
    r = build(
        [pix],
        ["2026-12"],
        "2026-12",
        sources(payments=[ResalePayment(date(2026, 12, 2), SALE, D(410), "Ana Exemplo")]),
        month_name,
    )
    assert [s.name for s in r.in_subjects] == ["Negócios"]  # não casou: continua aqui para você marcar


def test_compares_with_the_same_days_of_the_previous_month():
    moves = [
        mv("2026-12-05", "PAGAMENTO DE PIX QR CODE", "Bar", "-100", "Bares", "Alimentação"),
        mv("2026-12-20", "PAGAMENTO DE PIX QR CODE", "Bar", "-500", "Bares", "Alimentação"),
        mv("2027-01-03", "PAGAMENTO DE PIX QR CODE", "Bar", "-300", "Bares", "Alimentação"),
        mv("2027-01-04", "DÉBITO AUTOMÁTICO", "Academia", "-90", "Academia", "Saúde"),
    ]
    r = build(moves, ["2026-12", "2027-01"], "2027-01", sources(statement_until=date(2027, 1, 10)), month_name)
    food = next(s for s in r.out_subjects if s.name == "Alimentação")
    assert (food.value, food.previous) == (D(300), D(100))  # dezembro só até o dia 10
    assert r.until == date(2027, 1, 10)
    assert r.before.went_out == D(100)
    assert r.totals.debits == D(90)
    assert r.changes[0].title == "Alimentação: R$ 200,00 a mais"
    assert r.changes[1].title == "Saúde apareceu: R$ 90,00"
    assert r.people == []  # QR code e débito são lojas, não pessoas


def test_marked_as_resale_leaves_the_screen():
    pix = mv("2026-12-02", "PIX RECEBIDO", "Cliente Novo", "150", "Compradores", "Negócios")
    r = build([pix], ["2026-12"], "2026-12", sources(marked={move_id(pix)}), month_name)
    assert r.in_subjects == []
    assert r.elsewhere_in == {RESALE: D(150)}
    assert [x.marked for x in r.marked] == [True]


def test_account_screen_api(tmp_path):
    client = make_client(tmp_path)
    body = client.get("/api/conta/resumo").json()
    assert (body["month"], body["months"], body["totals"]) == (None, [], None)
    assert body["out_options"]
    saved = client.post("/api/conta/categorias", json={"key": "PAULO", "direction": "entrada", "category": IGNORE})
    assert saved.json()["message"] == "Não entra mais na conta."
    bad = client.post("/api/conta/categorias", json={"key": "PAULO", "direction": "x", "category": None})
    assert bad.status_code == 422
    marked = client.post("/api/conta/revenda", json={"id": "2026-12-02|X|150", "revenda": True}).json()
    assert marked["message"].startswith("Marcado como Revenda")
    assert client.post("/api/conta/extrato", content=b"").status_code == 422
