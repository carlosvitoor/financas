from datetime import date
from decimal import Decimal as D

from financas.gastos.cartoes.analysis import (
    categorize,
    commitments,
    display_names,
    installments,
    subscriptions,
)
from financas.gastos.cartoes.categories import UNCATEGORIZED, CategoryStore
from financas.gastos.cartoes.models import Statement, Transaction
from financas.gastos.cartoes.readers.itau import merchant_key, parse_columns

HEADER = (
    "Postagem: 24/11/2026 Vencimento: 01/12/2026 Emissão: 24/11/2026 Cartão 5555.XXXX.XXXX.9999 "
    "Total desta fatura 1.507,51 Limite total de crédito 10.000,00 Limite disponível 6.000,00 "
    "Próxima fatura 50,00 Total para próximas faturas 150,00 Repasse de IOF em R$ 3,50 "
    "Total dos lançamentos atuais 1.507,51"
)
COLUMNS = [
    [  # coluna esquerda da página 2
        "Pagamentos efetuados",
        "DATA VALOR EM R$",
        "30/10 Pagamento via conta -8.712,11",
        "Total dos pagamentos -8.712,11",
        "Lançamentos: compras e saques",
        "DATA ESTABELECIMENTO VALOR EM R$",
        "28/09 MP *GROWTHSUPP 02/06 50,00",
        "outros Osasco",
        "25/10 BestMarketSAO PAULOBRA 25,66",
        "supermercado SAO PAULO",
        "27/06 PAGAMENTO*IntensiveCaS 290,00",
        "lazerOsasco",
        "20/12 PADARIA VIRADA 10,00",
        "ALIMENTAÇÃO .SAO PAULO",
    ],
    [  # coluna direita
        "DATA ESTABELECIMENTO VALOR EM R$",
        "01/11 EBN*SPOTIFYCURITIBABRA 31,90",
        "outros CURITIBA",
        "20/11 SHOTGUN* PRODUTORA EX DS -43,04",
        "serviços SAO PAULO",
        "Lançamentos internacionais",
        "DATA ESTABELECIMENTO US$ R$",
        "29/10N2G EXPORT4029357733SGP 1.139,49",
        "1.068,31 BRL 190,87",
        "Dólar de Conversão R$ 5,97",
        "Total transações inter. em R$ 1.139,49",
        "Compras parceladas - próximas faturas",
        "DATA ESTABELECIMENTO VALOR EM R$",
    ],
    [  # o quadro de parcelas continua na coluna seguinte
        "DATA ESTABELECIMENTO VALOR EM R$",
        "28/09 MP *GROWTHSUPP 03/06 50,00 Limite de crédito 10.000,00",
        "Próxima fatura 50,00 Juros da compra parcelada 5,99 % am",
    ],
]


def test_parser_reads_columns_sections_and_categories():
    s = parse_columns(HEADER, COLUMNS, file_name="itau.pdf")
    assert (s.due, s.closing, s.card_last4, s.total) == (date(2026, 12, 1), date(2026, 11, 24), "9999", D("1507.51"))
    by_name = {t.description: t for t in s.transactions}
    assert "Pagamento via conta" not in by_name  # pagamento da fatura anterior
    assert by_name["PAGAMENTO*IntensiveCaS"].amount == D("290.00")  # compra com nome "PAGAMENTO*"
    assert by_name["MP *GROWTHSUPP"].installment == (2, 6)
    assert by_name["BestMarketSAO PAULOBRA"].bank_category == "supermercado"
    assert by_name["PAGAMENTO*IntensiveCaS"].bank_category == "lazer"  # "lazerOsasco"
    assert by_name["PADARIA VIRADA"].bank_category == "alimentação"  # formato antigo
    assert by_name["PADARIA VIRADA"].day == date(2025, 12, 20)  # depois do fechamento = ano anterior
    assert by_name["SHOTGUN* PRODUTORA EX DS"].kind == "estorno"
    n2g = by_name["N2G EXPORT4029357733SGP"]  # data colada na descrição
    assert n2g.international
    assert n2g.amount == D("1139.49")
    assert n2g.bank_category is None
    assert any(t.kind == "iof" and t.amount == D("3.50") for t in s.transactions)
    assert [t.amount for t in s.future] == [D("50.00")]  # primeiro valor da linha
    # 50 + 25,66 + 290 + 10 + 31,90 - 43,04 + 1.139,49 + 3,50 (IOF) = 1.507,51
    assert s.spent == D("1507.51")
    assert s.problems == []


def test_parser_reports_mismatch_with_printed_total():
    s = parse_columns(HEADER.replace("atuais 1.507,51", "atuais 9.999,99"), COLUMNS, file_name="x.pdf")
    assert s.problems
    assert "difere do total impresso" in s.problems[0]


def test_merchant_key_is_stable_across_layouts():
    assert merchant_key("MP *GROWTHSUPP 02/06") == merchant_key("MP*GROWTHSUPP01/06")
    assert merchant_key("EBN*CRUNCHYROCURITIBABR") == merchant_key("EBN *CRUNCHYROLL")
    assert merchant_key("Google GOOGLE*ONE 22MSA")[:9] == merchant_key("Google One")
    assert merchant_key("EMV Metrô*156953540SAO") == merchant_key("EMV Metrô*157214322SAO")


# -- análises -----------------------------------------------------------------------------


def txn(day, desc, amount, category=None, installment=None, kind="compra", international=False):
    return Transaction(day, desc, D(amount), merchant_key(desc), category, installment, international, kind)


def statement(competence, items, **extra):
    year, month = map(int, competence.split("-"))
    s = Statement("itau", "Itaú", f"itau_{competence}.pdf", date(year, month, 1), None, D(0), "9999", **extra)
    s.transactions = items
    s.total = s.spent
    return s


def history():
    months = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    out = [
        statement(
            m,
            [
                txn(date(2026, i + 6, 1), "EBN*SPOTIFY", "31.90", "outros"),
                txn(date(2026, i + 6, 2), "GYM EXEMPLO ACADEMIA", "129.90", "lazer"),
                txn(date(2026, i + 6, 3), "PIZZA HUT", "22.90", "restaurante"),  # hábito, não assinatura
                txn(date(2026, i + 6, 4), "MERCADO", "300.00", "supermercado"),
            ],
        )
        for i, m in enumerate(months)
    ]
    last = statement(
        "2026-12",
        [
            txn(date(2026, 11, 1), "EBN*SPOTIFY", "31.90", "outros"),
            txn(date(2026, 11, 2), "GYM EXEMPLO ACADEMIA", "129.90", "lazer"),
            txn(date(2026, 11, 3), "LOJA NOVA", "900.00", "outros"),
            txn(date(2026, 11, 4), "MERCADO", "800.00", "supermercado"),
            txn(date(2026, 9, 28), "AIRBNB", "164.66", "viagem", installment=(4, 6)),
            txn(date(2026, 11, 5), "TV NOVA", "100.00", "eletronicos", installment=(1, 3)),
            txn(date(2026, 11, 6), "STEAM", "200.00", international=True),
            txn(date(2026, 11, 24), "IOF de compras internacionais", "7.00", "IOF", kind="iof"),
            *[txn(date(2026, 11, 10), "CAFE", "8.00", "restaurante") for _ in range(16)],
        ],
        limit_total=D("3000"),
        limit_available=D("500"),
    )
    return [*out, last]


def test_categories_user_rule_wins_over_bank():
    spends = categorize(history(), {merchant_key("LOJA NOVA"): "Casa"})
    cats = {sp.txn.description: (sp.category, sp.source) for sp in spends if sp.competence == "2026-12"}
    assert cats["LOJA NOVA"] == ("Casa e manutenção", "você")  # "Casa" (nome antigo) vira a categoria nova
    assert cats["MERCADO"] == ("Mercado", "banco")
    assert cats["EBN*SPOTIFY"] == (
        "Streaming e música",
        "automática",
    )  # serviço conhecido que o banco chama de "outros"
    other = categorize([statement("2026-12", [txn(date(2026, 11, 1), "LOJA DESCONHECIDA", "10.00", "outros")])], {})
    assert (other[0].category, other[0].source) == (UNCATEGORIZED, "—")  # "outros" fica para você
    # o IOF segue a compra internacional que o gerou (aqui, a STEAM)
    assert cats["IOF (Jogos e cartas)"] == ("Jogos e cartas", "automática")
    lone = categorize(
        [statement("2026-12", [txn(date(2026, 11, 24), "IOF de compras internacionais", "7.00", "IOF", kind="iof")])],
        {},
    )
    assert (lone[0].category, lone[0].source) == ("IOF e taxas", "banco")  # sem compra internacional na fatura


def test_iof_is_split_by_the_international_purchases():
    st = statement(
        "2026-11",
        [
            txn(date(2026, 10, 12), "THEPOKEMONCOMPANYINB", "527.95", international=True),
            txn(date(2026, 10, 17), "N2GEXPORT4029357733SGP", "2861.84", international=True),
            txn(date(2026, 10, 25), "IOF de compras internacionais", "118.64", "IOF", kind="iof"),
        ],
    )
    spends = categorize([st], {merchant_key("N2GEXPORT4029357733SGP"): "Estoque Mercado Livre"})
    iof = {sp.category: sp.txn.amount for sp in spends if sp.txn.kind == "iof"}
    assert iof == {"Estoque Mercado Livre": D("100.16"), "Jogos e cartas": D("18.48")}


def test_subscriptions_installments_and_commitments():
    statements = history()
    spends = categorize(statements, {})
    names = display_names(spends)
    window = [s.competence for s in statements]
    subs = subscriptions(spends, window)
    assert {s.name for s in subs} == {"EBN*SPOTIFY", "GYM EXEMPLO ACADEMIA"}  # pizza é hábito
    parcels = installments(statements[-1], names)
    # ordenadas pelo que ainda falta pagar
    assert [(p.name, p.remaining, p.remaining_total) for p in parcels] == [
        ("AIRBNB", 2, D("329.32")),
        ("TV NOVA", 2, D("200.00")),
    ]
    plan = commitments({"itau": "2026-12"}, parcels, subs, months=3)
    assert [(c["competence"], c["installments"]) for c in plan] == [
        ("2027-01", D("264.66")),
        ("2027-02", D("264.66")),
        ("2027-03", D("0")),
    ]
    assert plan[0]["subscriptions"] == D("161.80")


def _management(month=None, budget=None):
    import json
    import tempfile
    from pathlib import Path

    from financas.core.categorias import SAIDA, Taxonomy
    from financas.gastos.cartoes.gestao import Budget, build

    # a categoria de negócio é sua (data/categorias.json), no grupo "Negócios"
    folder = Path(tempfile.mkdtemp())
    custom = {
        "categorias": [{"nome": "Estoque Mercado Livre", "grupo": "Negócios", "direcao": "saida", "palavras": []}]
    }
    (folder / "categorias.json").write_text(json.dumps(custom), encoding="utf-8")
    tax = Taxonomy.load(folder / "categorias.json")
    statements = history()
    statements[-1].transactions.append(txn(date(2026, 11, 8), "N2G EXPORT", "1000.00", "outros"))
    statements[-1].total = statements[-1].spent
    spends = categorize(statements, {"N2GEXPORT": "Estoque Mercado Livre", "CAFE": "Bares e restaurantes"}, tax)
    return build(statements, spends, budget or Budget(), month, lambda c: tax.group(c, SAIDA))


def test_management_splits_business_and_shows_where_to_cut():
    from financas.gastos.cartoes.gestao import Budget

    v = _management(budget=Budget(D("2400"), {"Bares e restaurantes": D("100")}))
    assert v.month == "2026-12"
    assert v.months[-1] == "2027-06"  # e mais 6 meses à frente, só com o que já está preso
    (card,) = v.cards
    assert (card.closed, card.business, card.personal) == (True, D("1000.00"), D("2461.46"))
    assert (v.personal, v.business, v.to_pay) == (D("2461.46"), D("1000.00"), D("3461.46"))
    assert v.room == D("-61.46")
    titles = [c.title for c in v.cuts]
    assert titles[0] == "Passou do teto em R$ 61,46"
    assert "Bares e restaurantes passou do teto em R$ 28,00" in titles  # 16 cafés de R$ 8
    assert "LOJA NOVA" not in " ".join(titles)
    assert any(t.startswith("CAFE: 16 vezes, R$ 128,00") for t in titles)
    assert "Assinaturas: R$ 1.941,60 por ano" in titles
    assert all("média" not in c.title + c.detail for c in v.cuts)  # sem comparação com média
    assert [line.category for line in v.business_lines] == ["Estoque Mercado Livre"]


def test_management_future_month_shows_only_what_is_committed():
    from financas.gastos.cartoes.gestao import Budget

    v = _management("2027-01", Budget(D("2000")))
    (card,) = v.cards
    assert (card.closed, card.to_pay) == (False, D("426.46"))  # parcelas 264,66 + assinaturas 161,80
    assert (v.personal, v.committed_personal, v.room) == (D(0), D("426.46"), D("1573.54"))
    assert v.cuts[0].title == "Cabem R$ 1.573,54 de compras novas"
    assert [(c.competence, [e.name for e in c.ending]) for c in v.commitments[:2]] == [
        ("2027-01", []),
        ("2027-02", ["AIRBNB", "TV NOVA"]),
    ]


def test_budget_store(tmp_path):
    from financas.gastos.cartoes.gestao import BudgetStore

    store = BudgetStore(tmp_path / "teto.json")
    store.set(None, D("3000"))
    store.set("Delivery", D("400"))
    store.set("Uber", D("200"))
    store.set("Uber", None)
    budget = store.load()
    assert (budget.total, budget.by_category) == (D("3000"), {"Delivery": D("400")})


def test_category_store(tmp_path):
    store = CategoryStore(tmp_path / "categorias.json")
    store.save("LOJANOVA", "Casa")
    store.save("PETZ", "Pets")
    store.save("XPTO", "Hobbies de mesa")
    store.save("PETZ", None)
    assert store.load() == {"LOJANOVA": "Casa", "XPTO": "Hobbies de mesa"}
    assert store.custom() == ["Hobbies de mesa"]


def test_cards_api(tmp_path):
    from conftest import make_client

    client = make_client(tmp_path)
    body = client.get("/api/cartoes/resumo").json()
    assert (body["months"], body["cards"], body["all_cards"]) == ([], [], [])
    assert body["category_groups"][0]["group"] == "Moradia"
    assert (
        client.post("/api/cartoes/teto", json={"valor": "3.000,00"}).json()["message"]
        == "Teto do mês (pessoal): R$ 3.000,00."
    )
    assert client.get("/api/cartoes/resumo").json()["budget_total"] == 3000.0
    assert client.post("/api/cartoes/teto", json={"categoria": "Delivery", "valor": "abc"}).status_code == 422
    assert client.post("/api/cartoes/teto", json={}).json()["message"] == "Teto do mês (pessoal) retirado."
    assert client.post("/api/cartoes/fatura", content=b"nao e pdf").status_code == 422
    saved = client.post("/api/cartoes/categorias", json={"merchant": "LOJANOVA", "category": " Casa "}).json()
    assert saved["message"] == "Categoria salva: Casa."
