from datetime import date
from decimal import Decimal as D

from financas.analise.conferencia.salario import PENDING_ADVANCE, Deposit, SalaryStatement, annual, compose
from financas.trabalho.holerites.api import Payslip, PayslipKind, PayslipLine


def line(desc, earning="0", deduction="0"):
    return PayslipLine("", desc, D(0), D(earning), D(deduction))


def slip(kind, competence, paid, net, *lines):
    return Payslip(competence, paid, tuple(lines), None, None, kind, net_total=D(net))


def deposit(day, amount, p):
    d = Deposit(day, D(amount), p)
    compose(p, d)
    return d


def test_year_in_parts_adds_up_to_what_hit_the_account():
    adv = slip(
        PayslipKind.ADIANTAMENTO, "2026-10", date(2026, 10, 15), "3400.00", line("PAGAMENTO ADIANTAMENTO", "3400.00")
    )
    folha = slip(
        PayslipKind.FOLHA,
        "2026-10",
        date(2026, 10, 30),
        "8386.78",
        line("DIAS TRABALHADOS", "8500.00"),
        line("DESCANSO SEMANAL REMUNERADO", "1200.00"),
        line("BANCO DE HORAS 75%", "6500.00"),
        line("I.N.S.S.", deduction="988.07"),
        line("I.R.R.F.", deduction="3274.55"),
        line("ADIANTAMENTO (Desconto)", deduction="3400.00"),
        line("COPART MEDICA BRADESCO TITULAR", deduction="115.50"),
        line("CONTRIBUICAO ASSISTENCIAL", deduction="35.10"),
    )
    nov_adv = slip(
        PayslipKind.ADIANTAMENTO, "2026-11", date(2026, 11, 13), "3400.00", line("PAGAMENTO ADIANTAMENTO", "3400.00")
    )
    st = SalaryStatement(
        2026,
        [
            deposit(date(2026, 10, 15), "3400.00", adv),
            deposit(date(2026, 10, 30), "8386.78", folha),
            deposit(date(2026, 11, 13), "3400.00", nov_adv),
        ],
        [],
        None,
    )
    earnings, deductions = annual(st)
    assert earnings["Hora extra e banco de horas"] == D("6500.00")
    assert earnings[PENDING_ADVANCE] == D("3400.00")  # folha de novembro ainda não saiu
    assert deductions["Impostos (INSS e IR)"] == D("4262.62")
    assert "Adiantamento já recebido" not in deductions
    assert sum(earnings.values()) - sum(deductions.values()) == D("3400.00") + D("8386.78") + D("3400.00")
