from datetime import date
from decimal import Decimal

from financas.trabalho.holerites.readers.recibo_portal_rh import parse_br_number, parse_payslip_text

SAMPLE = """Competência:
10/2026
DATA DO PAGAMENTO: 30/10/2026
0001 SALARIO 30,00 R$ 8.500,00 R$ 0,00
0120 BANCO DE HORAS 75% 80,00 R$ 6.500,00 R$ 0,00
0125 DESCANSO SEMANAL REMUNERADO 1,00 R$ 1.200,00 R$ 0,00
0801 I.N.S.S. 14,00 R$ 0,00 R$ 988,07
Salário Base Sal.Contr.INSS
R$ 8.500,00 R$ 16.200,00
Faixa IRRF Base IRRF
R$ 15.211,93 R$ 27.50
"""


def test_parse_br_number_both_formats():
    assert parse_br_number("R$ 1.234,56") == Decimal("1234.56")
    assert parse_br_number("27.50") == Decimal("27.50")


def test_parse_payslip_text():
    payslip = parse_payslip_text(SAMPLE)
    assert payslip.competence == "2026-10"
    assert payslip.paid_on == date(2026, 10, 30)
    assert payslip.base_salary == Decimal("8500.00")
    assert payslip.earning("BANCO DE HORAS") == Decimal("6500.00")
    assert payslip.reference("BANCO DE HORAS") == Decimal("80.00")
    assert payslip.earning("DESCANSO SEMANAL") == Decimal("1200.00")
    assert payslip.deduction("I.N.S.S") == Decimal("988.07")
    assert payslip.ir_bracket_pct == Decimal("27.50")


def test_non_payslip_text_is_ignored():
    assert parse_payslip_text("qualquer outro documento") is None
