from datetime import date
from decimal import Decimal as D

from fastapi import APIRouter

import financas.telas as registry
from financas.analise.fluxo.presenter import present_flow
from financas.analise.fluxo.service import FluxoService
from financas.core.flows import ENTRADA, SAIDA, FlowItem, FlowResult, FlowSource
from financas.core.modules import ModuleSpec

TODAY = date(2026, 11, 27)


def flow(year):
    return FlowResult(
        sources=[
            FlowSource("salario", "Salário", ENTRADA, "#/salario"),
            FlowSource("cartao-itau", "Cartão Itaú 9999", SAIDA, "#/cartoes"),
        ],
        items=[
            FlowItem("2026-01", "salario", "salario", "Salário", D("5000")),
            FlowItem("2026-01", "cartao-itau", "alimentacao", "Alimentação", D("1000")),
            FlowItem("2026-08", "salario", "salario", "Salário", D("3000")),
            FlowItem("2026-08", "cartao-itau", "sem_categoria", "Sem categoria", D("4000")),
            FlowItem("2026-08", "cartao-itau", "lazer", "Lazer", D("500")),
            FlowItem("2026-12", "salario", "13", "13º salário", D("2000"), projected=True),
            FlowItem("2026-12", "cartao-itau", "parcelas", "Parcelas já contratadas", D("300"), projected=True),
        ],
        years={2026},
    )


def test_monthly_balance_running_total_and_kpis():
    out = present_flow(FluxoService(flow, TODAY).report(2026))
    jan, aug, dec = out.months[0], out.months[7], out.months[11]
    assert (jan.entradas, jan.saidas, jan.saldo, jan.acumulado) == (5000.0, 1000.0, 4000.0, 4000.0)
    assert (aug.saldo, aug.acumulado) == (-1500.0, 2500.0)
    assert (dec.entradas_projected, dec.saidas_projected, dec.acumulado) == (2000.0, 300.0, 4200.0)
    assert out.kpis.saldo == 4200.0
    assert out.kpis.negative_months == 1
    assert out.kpis.worst.month == "2026-08"
    titles = [i.title for i in out.insights]
    assert "1 mês(es) no vermelho: ago" in titles
    assert "Maior saída: Alimentação" in titles  # "Sem categoria" (R$ 4.000) não conta como insight
    assert any(t.startswith("Saídas incluídas: Cartão Itaú 9999") for t in titles)


def test_new_expense_module_appears_automatically(tmp_path, monkeypatch):
    """Um módulo novo que declara `flows` aparece em Entradas x Saídas sem mudar mais nada."""

    def bills(ctx, year, today):
        return FlowResult(
            sources=[FlowSource("contas", "Contas de casa", SAIDA, "#/contas")],
            items=[FlowItem(f"{year}-03", "contas", "moradia", "Moradia", D("1200"))],
            years={year},
        )

    fake = ModuleSpec(
        id="contas", title="Contas de casa", router=APIRouter(), subject="gastos", group="Saídas", flows=bills
    )
    monkeypatch.setattr(registry, "MODULES", (*registry.MODULES, fake))
    from conftest import make_client

    body = make_client(tmp_path).get("/api/fluxo/resumo?ano=2026").json()
    contas = next(s for s in body["sources"] if s["id"] == "contas")
    assert contas == {
        "id": "contas",
        "label": "Contas de casa",
        "direction": "saida",
        "href": "#/contas",
        "actual": 1200.0,
        "projected": 0.0,
    }
    assert body["months"][2]["saidas"] == 1200.0
    assert body["saida_categories"][0]["label"] == "Moradia"


def test_statement_is_the_base_and_sources_become_checks():
    """Mês com extrato: vale o extrato; holerite/fatura daquele mês só conferem. Mês sem extrato: vale a fonte."""

    def flow(year):
        return FlowResult(
            sources=[
                FlowSource("salario", "Salário", ENTRADA, "#/salario"),
                FlowSource("cartao-itau", "Cartão Itaú", SAIDA, "#/cartoes"),
                FlowSource("conta", "Conta", SAIDA, "#/conta"),
            ],
            items=[
                FlowItem("2026-01", "salario", "salario", "Salário", D("5000")),  # holerite
                FlowItem("2026-01", "cartao-itau", "lazer", "Lazer", D("900")),  # compras da fatura
                FlowItem("2026-01", "salario", "salario", "Salário", D("5000"), cash=True, covers="salario"),
                FlowItem("2026-01", "cartao-itau", "fatura", "Fatura paga", D("1000"), cash=True, covers="cartao-itau"),
                FlowItem("2026-01", "conta", "moradia", "Moradia", D("1500"), cash=True),
                FlowItem("2026-02", "salario", "salario", "Salário", D("5100"), projected=True),  # sem extrato
            ],
            years={2026},
            cash_months={"2026-01"},
        )

    report = FluxoService(flow, TODAY).report(2026)
    out = present_flow(report)
    jan, feb = out.months[0], out.months[1]
    assert (jan.entradas, jan.saidas) == (5000.0, 2500.0)  # extrato: salário 5.000; fatura paga 1.000 + moradia 1.500
    assert feb.entradas == 5100.0
    checks = {c.id: c for c in out.checks}
    assert checks["salario"].ok
    assert checks["salario"].by_statement == 5000.0
    assert (checks["cartao-itau"].by_statement, checks["cartao-itau"].by_source, checks["cartao-itau"].ok) == (
        1000.0,
        900.0,
        False,
    )
