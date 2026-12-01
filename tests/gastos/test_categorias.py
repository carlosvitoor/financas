from financas.core.categorias import ENTRADA, SAIDA, Taxonomy


def test_two_levels_and_automatic_match():
    tax = Taxonomy.load()
    assert (tax.match("UberUBER*TRIPHELP.U"), tax.group("Uber")) == ("Uber", "Locomoção")
    assert tax.match("Emv Metrô*145498705") == "Metrô, ônibus e trem"
    assert tax.match("QUINTOANDAR") == "Aluguel"
    assert tax.group("Aluguel") == "Moradia"
    assert tax.match("REND PAGO APLIC AUT MAIS", ENTRADA) == "Rendimentos"
    assert tax.match("LOJA QUALQUER") is None


def test_old_names_still_work():
    tax = Taxonomy.load()
    assert tax.resolve("Transporte") == "Outros transportes"
    assert tax.resolve("Casa") == "Casa e manutenção"
    assert tax.resolve("Apostas", ENTRADA) == "Prêmios de apostas"
    assert tax.group("Transporte") == "Locomoção"


def test_user_categories_and_whole_word_keywords(tmp_path):
    path = tmp_path / "categorias.json"
    tax = Taxonomy.load(path)
    tax.save_category("Barbearia", "Cuidados pessoais", SAIDA, ["SEU ZE"])
    tax.set_words("Metrô, ônibus e trem", ["TOP"])
    again = Taxonomy.load(path)
    assert again.match("SEU ZE BARBER") == "Barbearia"
    assert again.group("Barbearia") == "Cuidados pessoais"
    assert again.categories[(SAIDA, "Barbearia")].custom
    assert again.match("PIX TOP RECARGA") == "Metrô, ônibus e trem"
    assert again.match("LAPTOP STORE") is None  # palavra inteira
    assert ("Cuidados pessoais", ["Barbearia"]) in again.options(SAIDA)


def test_categories_api_classifies_cards_and_account(tmp_path):
    from conftest import make_client

    client = make_client(tmp_path)
    body = client.get("/api/categorias/resumo").json()
    assert body["saida_groups"][0]["group"] == "Moradia"
    assert body["pending"] == []
    assert (
        client.post(
            "/api/categorias/categoria", json={"name": "Barbearia", "group": "Cuidados pessoais", "direction": "saida"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/categorias/classificar",
            json={"source": "conta", "key": "FULANO", "direction": "saida", "category": "Barbearia"},
        ).status_code
        == 200
    )
    import json

    assert json.loads((tmp_path / "conta" / "regras.json").read_text(encoding="utf-8"))["saida"] == {
        "FULANO": "Barbearia"
    }


def test_remove_custom_category(tmp_path):
    tax = Taxonomy.load(tmp_path / "categorias.json")
    tax.save_category("Importação", "Negócios", SAIDA, ["CORREIOS"])
    tax.remove_category("Importação", SAIDA)
    tax.save_category("Estoque", "Negócios", SAIDA, ["CORREIOS"])
    again = Taxonomy.load(tmp_path / "categorias.json")
    assert (SAIDA, "Importação") not in again.categories
    assert again.match("CORREIOS SEDE") == "Estoque"


def test_rename_custom_category_keeps_group_and_words(tmp_path):
    tax = Taxonomy.load(tmp_path / "categorias.json")
    tax.save_category("Fornecedor", "Negócios", SAIDA, ["FULANO"])
    tax.rename_category("Fornecedor", "Fornecedores", SAIDA)
    again = Taxonomy.load(tmp_path / "categorias.json")
    assert (SAIDA, "Fornecedor") not in again.categories
    assert again.group("Fornecedores") == "Negócios"
    assert again.match("PIX FULANO") == "Fornecedores"
