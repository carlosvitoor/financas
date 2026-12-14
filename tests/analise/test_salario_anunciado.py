"""Salário anunciado pelo banco substitui o previsto do mesmo dia, sem contar duas vezes."""

from datetime import date
from decimal import Decimal as D

from financas.analise.patrimonio.cycles import Event, Pay
from financas.analise.patrimonio.events import merge_announced


def test_anunciado_no_dia_do_adiantamento_substitui_o_adiantamento():
    previsto = [
        Event(date(2026, 12, 15), "Adiantamento", D("3683.88"), "salário", "", Pay.ADVANCE),
        Event(date(2026, 12, 18), "13º · 2ª parcela", D("3900.95"), "salário", "", Pay.EXTRA),
    ]
    anunciado = [Event(date(2026, 12, 15), "Salário (anunciado pelo banco)", D("3683.88"), "salário", "", Pay.PAYROLL)]
    out = merge_announced(previsto, anunciado)
    assert sorted(e.label for e in out) == ["13º · 2ª parcela", "Adiantamento"]
    assert sum(e.amount for e in out) == D("7584.83")


def test_anunciado_longe_de_tudo_tira_a_folha_do_mes():
    previsto = [Event(date(2027, 1, 29), "Folha", D("2604.24"), "salário", "", Pay.PAYROLL)]
    anunciado = [Event(date(2027, 1, 22), "Salário", D("2600"), "salário", "", Pay.PAYROLL)]
    out = merge_announced(previsto, anunciado)
    assert [e.amount for e in out] == [D("2600")]
