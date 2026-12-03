"""Coparticipação médica: o total do extrato sai da folha prevista da mesma competência (dados sintéticos)."""

from datetime import date
from decimal import Decimal as D

from financas.trabalho.holerites.copays import Copay
from financas.trabalho.salario.domain import ADVANCE, PAYROLL, Category, Entry
from financas.trabalho.salario.service import SalarioService


def test_copay_comes_out_of_the_same_month_payroll_only():
    service = SalarioService(
        None, None, list, date(2026, 12, 3), copays=lambda: [Copay("2026-12", D("546.20"), "c.pdf")]
    )
    entries = [
        Entry(date(2026, 12, 15), Category.SALARIO, ADVANCE, D("3000"), True),
        Entry(date(2026, 12, 30), Category.SALARIO, PAYROLL, D("3100"), True, "salário-base"),
        Entry(date(2027, 1, 29), Category.SALARIO, PAYROLL, D("3100"), True),  # sem coparticipação de janeiro
    ]
    out = service._minus_copays(entries)
    assert [e.net for e in out] == [D("3000"), D("2553.80"), D("3100")]
    assert out[1].detail == "salário-base; menos a coparticipação médica de 12/2026 (R$ 546,20)"
