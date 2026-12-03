"""Começo dos dados no salário: os holerites antigos continuam na conta (13º e médias dependem do ano
inteiro); só os pagamentos de antes do começo deixam de aparecer (dados sintéticos)."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

from financas.trabalho.salario.domain import ADVANCE, PAYROLL, Category, Entry
from financas.trabalho.salario.service import SalarioService


def test_payments_before_the_start_are_hidden_but_the_calculation_keeps_them(monkeypatch):
    service = SalarioService(None, None, list, date(2026, 12, 3), since=date(2026, 10, 11))
    entries = [
        Entry(date(2026, 9, 30), Category.SALARIO, PAYROLL, D("3000"), False),
        Entry(date(2026, 10, 15), Category.SALARIO, ADVANCE, D("2000"), False),
        Entry(date(2026, 12, 18), Category.DECIMO, "13º", D("3900"), True),
    ]
    monkeypatch.setattr(service, "_report", lambda year: SimpleNamespace(entries=list(entries)))
    assert [e.day for e in service.report(2026).entries] == [date(2026, 10, 15), date(2026, 12, 18)]
