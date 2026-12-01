from datetime import date
from decimal import Decimal as D

import pytest
from fastapi import APIRouter

from financas.analise.entradas.presenter import present_income
from financas.analise.entradas.service import EntradasService
from financas.core.flows import ENTRADA, FlowItem, FlowResult, FlowSource
from financas.core.modules import ModuleSpec

TODAY = date(2026, 11, 27)


def flow(year):
    return FlowResult(
        sources=[
            FlowSource("salario", "Salário", ENTRADA, "#/salario"),
            FlowSource("mercado_livre", "Mercado Livre", ENTRADA, "#/mercado-livre"),
        ],
        items=[
            FlowItem("2026-10", "salario", "salario", "Salário", D("3400.00")),
            FlowItem("2026-10", "salario", "salario", "Salário", D("3000.00")),
            FlowItem("2026-10", "salario", "banco_horas", "Banco de horas", D("5582.50")),
            FlowItem("2026-11", "salario", "salario", "Salário", D("2891.78"), projected=True),
            FlowItem("2026-12", "salario", "13", "13º salário", D("3900.95"), projected=True),
            FlowItem("2026-10", "mercado_livre", "mercado_livre", "Mercado Livre (lucro)", D("40")),
            FlowItem("2026-11", "mercado_livre", "mercado_livre", "Mercado Livre (lucro)", D("-5")),  # prejuízo reduz
        ],
        years={2025, 2026},
        notes=["nota do salário"],
    )


def test_months_sum_all_categories_and_keep_projection_apart():
    out = present_income(EntradasService(flow, TODAY).report(2026))
    oct_, nov, dec = out.months[9], out.months[10], out.months[11]
    assert oct_.values == {"salario": 6400.0, "banco_horas": 5582.50, "mercado_livre": 40.0}
    assert (nov.actual, nov.projected) == (-5.0, 2891.78)
    assert dec.projected_values == {"13": 3900.95}
    assert out.kpis.received == round(6400.00 + 5582.50 + 40 - 5, 2)
    assert [(s.id, s.href) for s in out.sources] == [
        ("salario", "#/salario"),
        ("banco_horas", "#/salario"),
        ("13", "#/salario"),
        ("mercado_livre", "#/mercado-livre"),
    ]
    assert out.years == [2025, 2026]
    assert out.notes == ["nota do salário"]


def test_new_income_source_shows_up_without_code_changes():
    def with_rent(year):
        result = flow(year)
        result.sources.append(FlowSource("aluguel", "Aluguel recebido", ENTRADA, "#/aluguel"))
        result.items.append(FlowItem("2026-10", "aluguel", "aluguel", "Aluguel recebido", D("1500")))
        return result

    out = present_income(EntradasService(with_rent, TODAY).report(2026))
    assert out.sources[-1].label == "Aluguel recebido"
    assert out.months[9].values["aluguel"] == 1500.0


def test_menu_groups_are_validated():
    with pytest.raises(ValueError):
        ModuleSpec(id="x", title="X", router=APIRouter(), subject="analise", group="Qualquer")


def test_income_endpoint(tmp_path):
    from conftest import make_client

    body = make_client(tmp_path).get("/api/entradas/resumo").json()
    assert body["year"] == date.today().year
    assert len(body["months"]) == 12
    assert any("Salário fora da conta" in w for w in body["warnings"])  # sem holerites no teste
