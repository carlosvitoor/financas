from datetime import date
from decimal import Decimal as D

import pytest

from financas.core.calendar import BrazilCalendar
from financas.trabalho.holerites.api import Payslip, PayslipKind, PayslipLine, VacationInfo
from financas.trabalho.holerites.readers.recibo_portal_rh import parse_payslip_text
from financas.trabalho.salario.domain import (
    BankPayment,
    Category,
    actual_entries,
    build_basis,
    cash_day,
    project,
    vacation_info,
    year_taxes,
)
from financas.trabalho.salario.irrf import irrf

CAL = BrazilCalendar()


# ---- IR: tabela progressiva (valores fictícios, conta feita à mão) -------------------------


@pytest.mark.parametrize(
    ("gross", "inss", "year", "expected"),
    [
        # base = bruto - INSS; IR = base x 27,5% - 908,73; acima de 7.350 não há redutor de 2026
        ("8500.00", "988.07", 2026, "1157.05"),  # (8.500,00 - 988,07) x 0,275 - 908,73 = 1.157,05075
        ("16200.00", "988.07", 2026, "3274.55"),  # (16.200,00 - 988,07) x 0,275 - 908,73 = 3.274,55075
        ("13000.02", "988.07", 2026, "2394.55"),  # = 2.394,55625: a folha trunca os centavos (não arredonda para ,56)
        ("9500.00", "951.62", 2025, "1442.07"),  # (9.500,00 - 951,62) x 0,275 - 908,73 = 1.442,0745
        ("4800.00", "500.00", 2025, "267.89"),  # desconto simplificado (607,20) vence o INSS: 4.192,80 x 0,225 - 675,49
    ],
)
def test_irrf_follows_the_progressive_table(gross, inss, year, expected):
    assert irrf(D(gross), D(inss), year) == D(expected)


def test_irrf_2026_reducer():
    assert irrf(D("4800"), D("500"), 2026) == 0  # isento até R$ 5.000
    assert irrf(D("4800"), D("500"), 2025) > 0
    assert 0 < irrf(D("6000"), D("650"), 2026) < irrf(D("6000"), D("650"), 2025)


# ---- parser: tipos de documento ------------------------------------------------------------


def doc(title, body, footer="DATA DO PAGAMENTO: 15/06/2026 - BANCO"):
    return f"{title}\nEmpresa\n{body}\n Total de Proventos Total de Descontos\n R$  1.000,00 R$  0,00\n Líquido R$  1.000,00\n{footer}"


def test_kinds_are_read_from_the_title():
    folha = parse_payslip_text(
        doc("RECIBO DE PAGAMENTO DE SALÁRIO Competência: 06/2026", "0002 DIAS TRABALHADOS 30.00 R$  1.000,00 R$  0,00")
    )
    adiant = parse_payslip_text(
        doc(
            "RECIBO DE PAGAMENTO DE ADIANTAMENTO QUINZENAL Competência: 06/2026",
            "0034 PAGAMENTO ADIANTAMENTO 0,00 R$  1.000,00",
        )
    )
    decimo = parse_payslip_text(
        doc(
            "RECIBO DE PAGAMENTO DE 13º SALÁRIO Competência: 07/2026",
            "0009 1a PARCELA 13o SALARIO 12.00 R$  1.000,00 R$  0,00",
        )
    )
    plr = parse_payslip_text(
        doc(
            "DEMONSTRATIVO PARTICIPAÇÃO DOS LUCROS E RESULTADOS Competência: 06/2026",
            "0174 PARTICIPACAO NOS LUCROS E RESULTADOS 0,00 R$  1.000,00",
        )
    )
    ferias = parse_payslip_text(
        doc(
            "RECIBO DE FÉRIAS ",
            "VENCIMENTO DAS FÉRIAS: 08/06/2026 PERIODO GOZO FERIAS: 03/08/2026 a 22/08/2026\n"
            "PERÍODO AQUISITIVO: 09/06/2025 a 08/06/2026 DATA DE RETORNO AO TRABALHO: 24/08/2026\n"
            "0038 FERIAS 20.00 R$  1.000,00 R$  0,00",
            "DATA DO PAGAMENTO: 29/07/2026 - BANCO",
        )
    )
    assert [p.kind for p in (folha, adiant, decimo, plr, ferias)] == [
        PayslipKind.FOLHA,
        PayslipKind.ADIANTAMENTO,
        PayslipKind.DECIMO_TERCEIRO,
        PayslipKind.PLR,
        PayslipKind.FERIAS,
    ]
    assert plr.earning("PARTICIPACAO") == D("1000.00")  # linha com um valor só
    assert ferias.competence == "2026-07"
    assert ferias.vacation.leave_start == date(2026, 8, 3)
    assert ferias.vacation.accrual_end == date(2026, 6, 8)
    assert folha.net == D("1000.00")


def test_single_value_deduction_line():
    p = parse_payslip_text(doc("RECIBO DE PAGAMENTO DE SALÁRIO Competência: 06/2025", "0003 I.N.S.S. 14,00 R$  733,58"))
    assert p.deduction("I.N.S.S") == D("733.58")
    assert p.earning("I.N.S.S") == 0


def test_year_digits_do_not_make_a_folha_look_like_13th():
    p = parse_payslip_text(
        doc("RECIBO DE PAGAMENTO DE SALÁRIO Competência: 12/2013", "0002 DIAS TRABALHADOS 30.00 R$  1.000,00 R$  0,00")
    )
    assert p.kind is PayslipKind.FOLHA


# ---- domínio: entradas e projeção ----------------------------------------------------------


def line(desc, earning="0", deduction="0", ref="0"):
    return PayslipLine("0000", desc, D(ref), D(earning), D(deduction))


def payslip(kind, competence, paid, net, lines=(), salary="8500.00", **extra):
    return Payslip(competence, paid, tuple(lines), D(salary), D("27.50"), kind=kind, net_total=D(net), **extra)


FOLHA_SET = payslip(
    PayslipKind.FOLHA,
    "2026-09",
    date(2026, 9, 30),
    "2891.78",
    [
        line("DIAS TRABALHADOS", "8500.00"),
        line("I.N.S.S.", deduction="988.07"),
        line("I.R.R.F.", deduction="1157.05"),
        line("ADIANTAMENTO (Desconto)", deduction="3400.00"),
        line("CONTRIBUICAO ASSISTENCIAL", deduction="35.00"),
        line("DESC REFEICAO/ALIMENTACAO", deduction="0.10"),
        line("COPART MEDICA BRADESCO TITULAR", deduction="28.00"),
    ],
)
FOLHA_OUT = payslip(
    PayslipKind.FOLHA,
    "2026-10",
    date(2026, 10, 30),
    "8386.78",
    [
        line("DIAS TRABALHADOS", "8500.00"),
        line("DESCANSO SEMANAL REMUNERADO", "1200.00"),
        line("BANCO DE HORAS 75%", "6500.00"),
        line("I.N.S.S.", deduction="988.07"),
        line("I.R.R.F.", deduction="3274.55"),
        line("ADIANTAMENTO (Desconto)", deduction="3400.00"),
        line("CONTRIBUICAO ASSISTENCIAL", deduction="35.00"),
        line("DESC REFEICAO/ALIMENTACAO", deduction="0.10"),
        line("COPART MEDICA BRADESCO TITULAR", deduction="115.50"),
    ],
)
FOLHA_AGO = payslip(
    PayslipKind.FOLHA,
    "2026-08",
    date(2026, 8, 31),
    "2798.23",
    [
        line("DIAS TRABALHADOS", "2833.33"),
        line("CONTRIBUICAO ASSISTENCIAL", deduction="35.00"),
        line("DESC REFEICAO/ALIMENTACAO", deduction="0.10"),
    ],
)
ADIANT_NOV = payslip(
    PayslipKind.ADIANTAMENTO, "2026-11", date(2026, 11, 13), "3400.00", [line("PAGAMENTO ADIANTAMENTO", "3400.00")]
)
DECIMO_1 = payslip(
    PayslipKind.DECIMO_TERCEIRO,
    "2026-07",
    date(2026, 7, 1),
    "4250.00",
    [line("1a PARCELA 13o SALARIO", "4250.00", ref="12")],
)
DOCS = [FOLHA_AGO, FOLHA_SET, FOLHA_OUT, ADIANT_NOV, DECIMO_1]


def test_folha_is_split_into_salary_and_bank():
    entries = actual_entries([FOLHA_OUT], CAL)
    bank = next(e for e in entries if e.category is Category.BANCO)
    assert bank.net == D("5582.50")  # (6.500,00 + 1.200,00) x (1 - 27,5%)
    assert sum(e.net for e in entries) == D("8386.78")


def test_folha_of_vacation_month_counts_in_its_own_month():
    folha_ago = payslip(PayslipKind.FOLHA, "2026-08", date(2026, 7, 29), "2798.23")
    assert cash_day(folha_ago, CAL) == date(2026, 8, 31)


def test_basis_reproduces_a_regular_month():
    basis = build_basis(DOCS, 2026)
    assert basis.advance == D("3400.00")
    # a folha real de setembro (2.891,78) menos a coparticipação de R$ 28: ela varia com o uso
    # e só entra na folha prevista quando o extrato dela chega
    assert basis.folha_net() == D("2919.78")


def test_projection_until_december():
    actual = actual_entries(DOCS, CAL)
    basis = build_basis(DOCS, 2026)
    bank = [BankPayment(date(2026, 12, 30), D("1000"), "banco")]
    projected, note = project(DOCS, actual, basis, 2026, date(2026, 11, 27), CAL, bank)
    got = [(e.day, e.label) for e in projected]
    assert got == [
        (date(2026, 11, 30), "Folha"),
        (date(2026, 12, 15), "Adiantamento"),
        (date(2026, 12, 18), "13º · 2ª parcela"),  # 20/12/2026 é domingo
        (date(2026, 12, 30), "Folha"),
        (date(2026, 12, 30), "Banco de horas"),
    ]
    bank_entry = projected[-1]
    assert bank_entry.net == D("725.00")  # na faixa de 27,5%, sem INSS extra (já no teto)
    assert "Sem as médias" in note


def test_thirteenth_second_parcel_with_and_without_averages():
    basis = build_basis(DOCS, 2026)
    projected, _ = project(DOCS, actual_entries(DOCS, CAL), basis, 2026, date(2026, 11, 27), CAL)
    second = next(e for e in projected if e.label == "13º · 2ª parcela")
    # variáveis de jan a nov = 7.700,00 (só a folha de outubro tem) / 11 meses = 700,00
    full = D("8500.00") + D("700.00")
    expected = full - D("4250.00") - D("988.07") - irrf(full, D("988.07"), 2026)
    assert second.net == expected.quantize(D("0.01"))


def test_nothing_is_projected_before_today_or_for_past_years():
    basis = build_basis(DOCS, 2026)
    projected, _ = project(DOCS, actual_entries(DOCS, CAL), basis, 2026, date(2026, 12, 31), CAL)
    assert projected == []


def test_vacation_info_and_tax_dedupe():
    recibo = payslip(
        PayslipKind.FERIAS,
        "2026-07",
        date(2026, 7, 29),
        "10000.00",
        [line("INSS NAS FERIAS", deduction="988.07"), line("I.R.R.F.  FERIAS", deduction="1300.00")],
        vacation=VacationInfo(date(2026, 8, 3), date(2026, 8, 22), date(2025, 6, 9), date(2026, 6, 8)),
    )
    folha_ago = payslip(
        PayslipKind.FOLHA,
        "2026-08",
        date(2026, 7, 29),
        "2798.23",
        [
            line("INSS NAS FERIAS", deduction="988.07"),
            line("I.R.R.F.  FERIAS", deduction="1300.00"),
            line("ADIANTAMENTO CONF. RECIBO FERIAS", deduction="10000.00"),
        ],
    )
    v = vacation_info([recibo])
    assert (v.next_right, v.deadline) == (date(2027, 6, 9), date(2028, 6, 8))
    taxes = year_taxes([recibo, folha_ago], 2026, CAL)
    assert taxes == {"inss": D("988.07"), "irrf": D("1300.00")}  # o recibo não conta em dobro


def test_salary_endpoint_without_payslips_returns_422(tmp_path):
    from conftest import make_client

    response = make_client(tmp_path).get("/api/salario/resumo")
    assert response.status_code == 422
