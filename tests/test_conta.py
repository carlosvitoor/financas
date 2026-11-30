from datetime import date, datetime
from decimal import Decimal as D

import pytest

from financas.core.filecache import FileCache
from financas.modules.conta import repository
from financas.modules.conta.analysis import analyze
from financas.modules.conta.classify import IGNORE, OTHER_CARD, PEOPLE, UNCATEGORIZED, Tag, classify, norm, recurring
from financas.modules.conta.models import AccountStatement, Entry
from financas.modules.conta.readers.itau import _clean

HOLDER = "JOAO EXEMPLO DA SILVA"


def e(day, kind, description, amount):
    return Entry(date.fromisoformat(day), kind, description, D(amount))


def by_name(moves):
    return {(m.entry.description or m.name, m.direction): m for m in moves}


def test_default_rules_do_not_count_twice():
    moves = classify(
        [
            e("2026-10-15", "SALÁRIO", "EMPRESA EXEMPLO S.A", "3400.00"),
            e("2026-10-30", "PAGAMENTO DE FATURA", "FATURA PAGA ITAU UNICLAS", "-8712.11"),
            e("2026-10-07", "ENTRADA", "RESGATE COFRINHOS", "2147.43"),
            e("2026-10-01", "SAÍDA", "APLICACAO COFRINHOS", "-500.00"),
            e("2026-10-26", "PIX RECEBIDO", "JOAO EXEMPLO DA SILVA", "719.24"),
            e("2026-02-24", "ENTRADA", "AQUISICAOBEM000000001 00", "60000.00"),
            e("2026-10-26", "PAGAMENTO DE PIX QR CODE", "NU PAGAMENTOS S/A", "-2672.25"),
            e("2026-10-07", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1278.73"),
            e("2026-10-13", "DÉBITO AUTOMÁTICO", "DA ELETROPAULO 1111", "-290.98"),
            e("2026-10-17", "PAGAMENTO DE PIX QR CODE", "AUTOPASS S.A.", "-5.40"),
            e("2026-10-20", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-530.00"),
            e("2026-10-20", "PIX RECEBIDO", "PAULO EXEMPLO LIMA", "220.00"),
            e("2026-10-26", "RENDIMENTOS", "REND PAGO APLIC AUT MAIS", "0.05"),
            e("2026-10-07", "PAGAMENTO DE BOLETO", "IMOBILIARIA EXEMPLO", "-1500.00"),
            e("2026-09-16", "PAGAMENTO DE PIX QR CODE", "BET365 SERVICOS LTDA.", "-50.00"),
            e("2026-09-20", "PIX RECEBIDO", "BET365 SERVICOS LTDA", "120.00"),
        ],
        {},
        HOLDER,
        issuers("itau"),
    )  # só o Itaú tem aba: o Nubank é "outro cartão"
    got = {(m.entry.description, m.direction): m.category for m in moves}
    assert got[("EMPRESA EXEMPLO S.A", "entrada")] == IGNORE
    assert got[("FATURA PAGA ITAU UNICLAS", "saida")] == IGNORE
    assert got[("RESGATE COFRINHOS", "entrada")] == IGNORE
    assert got[("APLICACAO COFRINHOS", "saida")] == IGNORE
    assert (
        got[("JOAO EXEMPLO DA SILVA", "entrada")] == IGNORE
    )  # Pix seu = dinheiro do Mercado Livre (lucro já conta lá)
    assert got[("AQUISICAOBEM000000001 00", "entrada")] == IGNORE  # crédito do consórcio
    assert got[("NU PAGAMENTOS S/A", "saida")] == OTHER_CARD
    assert got[("QUINTOANDAR", "saida")] == "Aluguel"
    assert got[("DA ELETROPAULO 1111", "saida")] == "Luz"
    assert got[("AUTOPASS S.A.", "saida")] == "Metrô, ônibus e trem"
    assert got[("MARIA EXEMPLO SOUZA", "saida")] == PEOPLE
    assert got[("PAULO EXEMPLO LIMA", "entrada")] == "Pix recebido"
    assert got[("REND PAGO APLIC AUT MAIS", "entrada")] == "Rendimentos"
    assert got[("IMOBILIARIA EXEMPLO", "saida")] == UNCATEGORIZED
    assert got[("BET365 SERVICOS LTDA.", "saida")] == "Apostas"
    assert got[("BET365 SERVICOS LTDA", "entrada")] == "Prêmios de apostas"
    assert next(m for m in moves if m.entry.description == "DA ELETROPAULO 1111").name == "Eletropaulo"


def test_user_rule_wins_and_applies_to_every_variation():
    entries = [
        e("2026-01-02", "PAGAMENTO DE BOLETO", "ADMINISTRADORA EXEMPLO", "-458.60"),
        e("2026-06-30", "PAGAMENTO DE BOLETO", "ADMINISTRADORA EXEMP", "-565.25"),  # nome truncado em outro mês
        e("2026-10-20", "PIX ENVIADO", "ANA EXEMPLO COSTA", "-2600.00"),
    ]
    rules = {"saida": {"ADMINISTRADORA EXEMPLO": "Condomínio", "ANA EXEMPLO COSTA": IGNORE}, "entrada": {}}
    moves = classify(entries, rules, HOLDER)
    assert [m.category for m in moves] == ["Condomínio", "Condomínio", IGNORE]
    assert moves[0].group == "Moradia"
    assert {m.source for m in moves} == {"você"}
    assert not moves[2].counted


def test_returned_pix_cancels_the_payment():
    moves = classify(
        [
            e("2026-05-11", "PAGAMENTO DE PIX QR CODE", "COPAG.COM - COMERCIO DE CARTAS", "-136.59"),
            e("2026-05-15", "PIX DEVOLVIDO", "COPAG.COM - COMERCIO DE CARTAS", "136.59"),
            e("2026-05-16", "PIX ENVIADO", "BEATRIZ EXEMPLO ROCHA", "-10.00"),
        ],
        {},
        HOLDER,
    )
    assert [m.counted for m in moves] == [False, False, True]


def test_statement_without_names_uses_the_amount_or_its_own_key():
    moves = classify(
        [
            e("2026-05-07", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1278.73"),
            e("2026-06-30", "PAGAMENTO DE PIX QR CODE", "", "-1278.73"),  # junho veio sem nome
            e("2026-07-02", "PIX RECEBIDO", "", "10993.77"),
            e("2026-07-03", "PIX RECEBIDO", "", "50.00"),
        ],
        {},
        HOLDER,
    )
    june = moves[1]
    assert (june.key, june.category, june.by_amount) == ("QUINTOANDAR", "Aluguel", True)
    assert moves[2].key != moves[3].key  # cada um sem nome pode ser classificado à parte
    assert moves[2].name == "Pix recebido sem nome (02/07)"


def test_recurring_needs_three_of_the_last_four_months():
    entries = [e(f"2026-{m:02d}-07", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1278.73") for m in (7, 8, 9, 10)]
    entries += [
        e("2026-10-10", "PIX ENVIADO", "JOAO SILVA", "-30.00"),
        e("2026-09-10", "PIX ENVIADO", "JOAO SILVA", "-30.00"),
    ]
    found = recurring(classify(entries, {}, HOLDER), ["2026-07", "2026-08", "2026-09", "2026-10"])
    assert [(r.name, r.monthly, r.months) for r in found] == [("Quintoandar", D("1278.73"), 4)]


def test_norm_ignores_accents_numbers_and_punctuation():
    assert norm("JOÃO DE ASSUNÇÃO") == norm("JOAO DE ASSUNCAO")
    assert norm("CONS PARCELA000000000002") == norm("CONS PARCELA000000000001") == "CONS PARCELA"
    assert norm("12.345.678 NOME EXEMPLO") == "NOME EXEMPLO"


def test_parser_drops_the_repeated_kind_when_the_bank_has_no_name():
    assert _clean("PIX RECEBIDO", "PIX RECEBIDO") == ""
    assert _clean("PAGAMENTO DE PIX QR CODE", "PAGAMENTO DE PIX QR CODE") == ""
    assert _clean("PAGAMENTO DE BOLETO", "PAG BOLETO ADMINISTRADORA EXEMP") == "ADMINISTRADORA EXEMP"


# ---- repositório: nomes padrão e extratos repetidos ------------------------------------


def fake_statement(start, end, issued, entries):
    return AccountStatement(
        bank="Itaú",
        holder=HOLDER,
        account="0001/0000000-0",
        start=date.fromisoformat(start),
        end=date.fromisoformat(end),
        issued=datetime.fromisoformat(issued),
        opening=D(0),
        closing=sum((x.amount for x in entries), D(0)),
        entries=entries,
    )


@pytest.fixture
def fake_pdfs(tmp_path, monkeypatch):
    """PDFs falsos: o conteúdo do arquivo diz qual extrato ele é."""
    statements = {}

    def parse(path):
        s = statements[path.read_text()]
        return AccountStatement(**{**s.__dict__, "entries": list(s.entries), "problems": [], "file_name": path.name})

    monkeypatch.setattr(repository.READERS, "read", parse)
    folder = tmp_path / "conta" / "itau"
    folder.mkdir(parents=True)

    def add(name, tag, statement):
        statements[tag] = statement
        (folder / name).write_text(tag)

    return folder, add


def test_files_get_standard_names_and_newest_statement_wins(fake_pdfs):
    folder, add = fake_pdfs
    add(
        "document.pdf",
        "out-a",
        fake_statement(
            "2026-10-01", "2026-10-31", "2026-11-27T11:00:00", [e("2026-10-05", "PIX ENVIADO", "JOAO SILVA", "-10")]
        ),
    )
    add(
        "document9.pdf",
        "out-b",
        fake_statement(
            "2026-10-01", "2026-10-31", "2026-11-27T12:00:00", [e("2026-10-05", "PIX ENVIADO", "JOAO SILVA", "-20")]
        ),
    )
    add(
        "parcial.pdf",
        "nov",
        fake_statement(
            "2026-11-01", "2026-11-15", "2026-11-27T12:00:00", [e("2026-11-03", "PIX ENVIADO", "JOAO SILVA", "-5")]
        ),
    )
    loaded = repository.AccountRepository(folder.parent, FileCache()).load()
    assert sorted(p.name for p in folder.iterdir()) == [
        "itau_2026-10.anterior.pdf.bak",
        "itau_2026-10.pdf",
        "itau_2026-11-01_a_2026-11-15.pdf",
    ]
    assert [x.amount for x in loaded.entries] == [D("-20"), D("-5")]  # o emitido por último vale; nada duplica
    assert [s.label for s in loaded.statements] == ["2026-10", "2026-11-01_a_2026-11-15"]
    account = analyze(loaded, {"entrada": {}, "saida": {}})
    assert account.months == ["2026-10"]  # só meses inteiros contam para "fixas"
    assert account.future_months(2026, date(2026, 11, 27)) == ["2026-12"]


def test_account_appears_in_fluxo_and_screen(fake_pdfs, tmp_path):
    _folder, add = fake_pdfs
    for month in (8, 9, 10):
        add(
            f"m{month}.pdf",
            f"m{month}",
            fake_statement(
                f"2026-{month:02d}-01",
                f"2026-{month:02d}-{30 if month == 9 else 31}",
                "2026-11-27T11:00:00",
                [
                    e(f"2026-{month:02d}-07", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1278.73"),
                    e(f"2026-{month:02d}-15", "SALÁRIO", "EMPRESA EXEMPLO S.A", "3400.00"),
                    e(f"2026-{month:02d}-20", "PIX RECEBIDO", "PAULO EXEMPLO LIMA", "100.00"),
                ],
            ),
        )
    from test_api import make_client

    client = make_client(tmp_path)
    body = client.get("/api/conta/resumo?ano=2026").json()
    assert body["kpis"]["saidas"] == 3836.19
    assert body["kpis"]["entradas"] == 300.0
    assert body["recurring"][0]["name"] == "Quintoandar"
    assert body["ignored"][0]["reason"].startswith("Salário")
    oct_ = body["months"][9]
    assert (oct_["entrou"], oct_["saiu"], oct_["balance_end"]) == (3500.0, 1278.73, 6663.81)
    detail = body["detail"]
    assert (detail["month"], detail["partial"], detail["salary"], detail["average_saidas"], detail["previous"]) == (
        "2026-10",
        False,
        3400.00,
        1278.73,
        2,
    )
    assert detail["top"][0]["name"] == "Quintoandar"
    saved = client.post(
        "/api/conta/categorias", json={"key": "PAULO EXEMPLO LIMA", "direction": "entrada", "category": IGNORE}
    ).json()
    assert saved["message"] == "Não entra mais na conta."
    assert client.get("/api/conta/resumo").json()["kpis"]["entradas"] == 0.0

    fluxo = client.get("/api/fluxo/resumo?ano=2026").json()
    conta = next(s for s in fluxo["sources"] if s["id"] == "conta-itau")
    assert conta["direction"] == "saida"
    assert conta["actual"] == 3836.19
    assert fluxo["months"][9]["by_source"]["conta-itau"] == 1278.73


def test_empty_folder(tmp_path):
    from test_api import make_client

    body = make_client(tmp_path).get("/api/conta/resumo").json()
    assert body["statements"] == []
    assert body["movements"] == []


def test_card_bill_with_its_own_tab_does_not_count():
    entries = [e("2026-10-26", "PAGAMENTO DE PIX QR CODE", "NU PAGAMENTOS S/A", "-2672.25")]
    assert classify(entries, {}, HOLDER)[0].category == OTHER_CARD  # sem faturas do Nubank
    moved = classify(entries, {}, HOLDER, issuers())[0]
    assert (moved.category, moved.reason) == (IGNORE, "Fatura do cartão Nubank: as compras já estão em Cartões")
    assert (moved.tag, moved.card, moved.card_name) == (Tag.CARD_BILL, "nubank", "Nubank")


def issuers(*ids):
    """Os cartões (com aba) como os leitores de fatura os descrevem (o mesmo que a tela usa)."""
    from financas.modules.cartoes.readers import READERS
    from financas.modules.conta.classify import CardIssuer

    return tuple(
        CardIssuer(r.id, r.meta["bank"], r.meta["payment_in_account"], r.meta["name_in_account"])
        for r in READERS.all()
        if not ids or r.id in ids
    )


def test_tags_say_what_each_movement_is():
    moves = classify(
        [
            e("2026-10-15", "SALÁRIO", "EMPRESA EXEMPLO S.A", "3400.00"),
            e("2026-10-30", "PAGAMENTO DE FATURA", "FATURA PAGA ITAU UNICLAS", "-8712.11"),
            e("2026-10-07", "ENTRADA", "RESGATE COFRINHOS", "2147.43"),
            e("2026-10-26", "PIX RECEBIDO", "JOAO EXEMPLO DA SILVA", "719.24"),
            e("2026-02-24", "ENTRADA", "AQUISICAOBEM000000001 00", "60000.00"),
        ],
        {},
        HOLDER,
        issuers(),
    )
    assert [m.tag for m in moves] == [Tag.SALARY, Tag.CARD_BILL, Tag.INVESTMENT, Tag.OWN_SALES, Tag.CONSORTIUM]


def test_rule_for_one_amount_beats_rule_for_the_person():
    moves = classify(
        [
            e("2026-09-01", "PIX RECEBIDO", "ANA EXEMPLO COSTA", "280.00"),
            e("2026-10-14", "PIX RECEBIDO", "ANA EXEMPLO COSTA", "200.00"),
        ],
        {
            "entrada": {"ANA EXEMPLO COSTA@280.00": "Ajuda de custo", "ANA EXEMPLO COSTA": "Outras entradas"},
            "saida": {},
        },
        HOLDER,
    )
    assert [m.category for m in moves] == ["Ajuda de custo", "Outras entradas"]
