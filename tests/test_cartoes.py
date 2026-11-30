from datetime import date
from decimal import Decimal as D

from financas.modules.cartoes.analysis import (
    categorize,
    commitments,
    display_names,
    insights,
    installments,
    invoices,
    subscriptions,
)
from financas.modules.cartoes.categories import UNCATEGORIZED, CategoryStore
from financas.modules.cartoes.models import Statement, Transaction
from financas.modules.cartoes.readers.itau import merchant_key, parse_columns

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


def test_insights_for_last_invoice():
    statements = history()
    spends = categorize(statements, {})
    names = display_names(spends)
    hist = invoices(statements, spends)
    current = [sp for sp in spends if sp.competence == "2026-12"]
    subs = subscriptions(spends, [s.competence for s in statements])
    parcels = installments(statements[-1], names)
    titles = [i.title for i in insights(statements[-1], current, hist[:-1], subs, parcels, names)]
    assert titles[0].startswith("Fatura ")
    assert "acima da sua média" in titles[0]
    assert "Mercado subiu bastante" in titles
    assert any(t.startswith("16 compras em CAFE") for t in titles)
    assert any(t.endswith("só de IOF") for t in titles)
    assert any("parcelada(s) nova(s)" in t for t in titles)
    assert any("do limite usado" in t for t in titles)  # 83% usado
    assert any("sem categoria" in t for t in titles)


def test_category_store(tmp_path):
    store = CategoryStore(tmp_path / "categorias.json")
    store.save("LOJANOVA", "Casa")
    store.save("PETZ", "Pets")
    store.save("XPTO", "Hobbies de mesa")
    store.save("PETZ", None)
    assert store.load() == {"LOJANOVA": "Casa", "XPTO": "Hobbies de mesa"}
    assert store.custom() == ["Hobbies de mesa"]


def test_cards_api(tmp_path):
    from test_api import make_client

    client = make_client(tmp_path)
    body = client.get("/api/cartoes/resumo").json()
    assert body["invoice"] is None
    assert body["cards"] == []
    assert "Mercado" in body["category_options"]
    assert body["category_groups"][0]["group"] == "Moradia"
    assert client.post("/api/cartoes/fatura", content=b"nao e pdf").status_code == 422
    saved = client.post("/api/cartoes/categorias", json={"merchant": "LOJANOVA", "category": " Casa "}).json()
    assert saved["message"] == "Categoria salva: Casa."
