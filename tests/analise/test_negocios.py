import json
from datetime import date
from decimal import Decimal as D

from financas.analise.negocios.router import _business
from financas.analise.negocios.service import Business, BusinessReport, Party, load_businesses


def test_no_business_comes_built_in_and_saved_ones_are_loaded(tmp_path):
    assert load_businesses(tmp_path) == []  # nada pessoal vem no código: cada um cria os seus
    (tmp_path / "negocios.json").write_text(
        json.dumps([{"nome": "Revenda", "entrada": "Compradores", "saida": "Fornecedor"}]), encoding="utf-8"
    )
    assert load_businesses(tmp_path) == [Business("Revenda", "Compradores", "Fornecedor")]


def test_business_totals(tmp_path):
    (tmp_path / "negocios.json").write_text(
        json.dumps([{"nome": "Revenda", "entrada": "Compradores", "saida": "Fornecedor"}]), encoding="utf-8"
    )
    p = Party("FULANO", "Fulano", "entrada", 2, D("300"), date(2026, 10, 1), "Compradores")
    report = BusinessReport(
        load_businesses(tmp_path)[0], {"2026-09": (D("300"), D("500")), "2026-10": (D("700"), D("500"))}, [p]
    )
    out = _business(report)
    assert (out.income, out.cost, out.result, out.margin) == (1000.0, 1000.0, 0.0, 0.0)
    assert [m.result for m in out.months] == [-200.0, 200.0]
