"""Salário anunciado pelo banco substitui o previsto do mesmo dia, sem contar duas vezes."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as Ns

from financas.analise.patrimonio.cycles import Event, Pay
from financas.analise.patrimonio.events import merge_announced, normal_month
from financas.trabalho import api


def test_anunciado_no_dia_do_adiantamento_substitui_o_adiantamento():
    previsto = [
        Event(date(2026, 12, 15), "Adiantamento", D("2000.00"), "salário", "", Pay.ADVANCE),
        Event(date(2026, 12, 18), "13º · 2ª parcela", D("2500.00"), "salário", "", Pay.EXTRA),
    ]
    anunciado = [Event(date(2026, 12, 15), "Salário (anunciado pelo banco)", D("2000.00"), "salário", "", Pay.PAYROLL)]
    out = merge_announced(previsto, anunciado)
    assert sorted(e.label for e in out) == ["13º · 2ª parcela", "Adiantamento"]
    assert sum(e.amount for e in out) == D("4500.00")


def test_anunciado_longe_de_tudo_tira_a_folha_do_mes():
    previsto = [Event(date(2027, 1, 29), "Folha", D("1500.00"), "salário", "", Pay.PAYROLL)]
    anunciado = [Event(date(2027, 1, 22), "Salário", D("2600"), "salário", "", Pay.PAYROLL)]
    out = merge_announced(previsto, anunciado)
    assert [e.amount for e in out] == [D("2600")]


def test_advance_announced_near_the_13th_does_not_replace_it():
    """Adiantamento anunciado para 15/12, 13º em 18/12 e folha em 30/12: são três entradas, nenhuma some."""
    projected = [
        Event(date(2026, 12, 18), "13º · 2ª parcela", D("3000"), "salário", "", Pay.EXTRA),
        Event(date(2026, 12, 30), "Folha", D("2500"), "salário", "", Pay.PAYROLL),
    ]
    announced = [Event(date(2026, 12, 15), "Salário (anunciado)", D("2800"), "salário", "", Pay.PAYROLL)]
    out = {(e.day.day, e.pay, e.amount) for e in merge_announced(projected, announced)}
    assert out == {
        (15, Pay.ADVANCE, D("2800")),
        (18, Pay.EXTRA, D("3000")),
        (30, Pay.PAYROLL, D("2500")),
    }


def test_one_off_discount_does_not_repeat_in_a_normal_month(monkeypatch):
    """Coparticipação médica de um mês não diminui o salário previsto dos seguintes: vale o salário-base."""
    basis = Ns(advance=D("1500"), folha_net=lambda: D("2500"))
    monkeypatch.setattr(
        api, "salary_service_with", lambda ctx, bank_projection: Ns(report=lambda year: Ns(basis=basis))
    )
    assert normal_month(None, 2026) == (D("1500"), D("2500"))
