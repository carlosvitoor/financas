from datetime import date
from decimal import Decimal as D

from financas.gastos.fixas.router import present
from financas.gastos.fixas.service import Fixed, FixedReport, Parcel, catalog
from financas.gastos.fixas.store import FixedStore


def test_catalog_knows_common_fixed_expenses():
    assert catalog("QUINTOANDAR") == ("Aluguel", "Moradia")
    assert catalog("ADMINISTRADORA DE CONDOMINIOS EXEMPLO") == ("Condomínio", "Moradia")
    assert catalog("DA CLARO CELULAR 12345") == ("Celular", "Contas da casa")
    assert catalog("Claro") == ("Celular", "Contas da casa")
    assert catalog("CLINICA EXEMPLO PSICOLOGIA") == ("Terapia", "Saúde")
    assert catalog("EBN *SPOTIFYCUR") == ("Spotify", "Assinaturas")
    assert catalog("EBN *CRUNCHYROLL") == ("Crunchyroll", "Assinaturas")
    assert catalog("Eletropaulo") == ("Luz", "Contas da casa")
    assert catalog("Bestmarket") is None
    assert catalog("Fulano de Tal") is None


def test_store_groups_renames_and_hides(tmp_path):
    store = FixedStore(tmp_path / "fixas.json")
    store.hide("conta:IMOBILIARIA EXEMPLO", True)
    store.group("conta:IMOBILIARIA EXEMPLO", "Aluguel")  # juntar volta a contar
    store.group("conta:CLINICA EXEMPLO PSICOLOGIA", "Terapia")
    store._save({**store.load(), "valores": {"Terapia": {"2026-12": "510.00"}}})
    store.rename("Terapia", "Psicóloga", ["conta:CLINICA EXEMPLO PSICOLOGIA"])
    data = store.load()
    assert data == {
        "grupos": {"conta:IMOBILIARIA EXEMPLO": "Aluguel", "conta:CLINICA EXEMPLO PSICOLOGIA": "Psicóloga"},
        "nao_fixas": [],
        "valores": {"Psicóloga": {"2026-12": "510.00"}},  # o valor informado acompanha o nome novo
        "mensal": {},
    }


def fixed(name, category, monthly, hidden=False):
    return Fixed(
        f"grupo:{name}",
        name,
        category,
        ("Conta corrente",),
        ("Pix",),
        (("conta:X", name, "Conta corrente"),),
        D(monthly),
        3,
        4,
        date(2026, 11, 9),
        "catálogo",
        hidden,
    )


def test_share_of_salary_housing_and_hidden_items():
    report = FixedReport(
        date(2026, 11, 27),
        [
            fixed("Aluguel", "Moradia", "1278.73"),
            fixed("Condomínio", "Moradia", "576.25"),
            fixed("Uma vez", "Lazer", "500", hidden=True),
        ],
        [Parcel("Tênis", "Cartão Itaú", 2, 3, D("100"), 1, D("100"), "2026-12")],
        [],
        ["Aluguel"],
        D("6172"),
        [],
    )
    out = present(report)
    assert (out.fixed_month, out.parcels_month) == (1854.98, 100.0)
    titles = [i.title for i in out.insights]
    assert "Moradia: R$ 1.854,98/mês" in titles
    assert any(t.startswith("Fixas + parcelas levam 32%") for t in titles)
