from datetime import date
from decimal import Decimal as D

from financas.core.calendar import BrazilCalendar
from financas.trabalho.ferias.domain import (
    Terms,
    allowed_starts,
    average_items,
    build_plan,
    can_start,
    competences,
    scenario,
    variable_value,
)
from financas.trabalho.holerites.api import Payslip, PayslipKind, PayslipLine, VacationInfo
from financas.trabalho.salario.api import Basis

CAL = BrazilCalendar()
SALARY = D("6000.00")
BASIS = Basis(SALARY, D("700.00"), D("0.4"), D("20.00"), 2026)


def line(desc, earning="0", deduction="0", ref="0"):
    return PayslipLine("0000", desc, D(ref), D(earning), D(deduction))


def folha(competence, *lines):
    year, month = map(int, competence.split("-"))
    return Payslip(competence, date(year, month, 28), tuple(lines), SALARY, D("27.5"), kind=PayslipKind.FOLHA)


def recibo(accrual_end=date(2026, 3, 1), leave=(date(2026, 4, 6), date(2026, 4, 25)), paid=date(2026, 4, 1)):
    accrual_start = accrual_end.replace(year=accrual_end.year - 1) + (date(2026, 1, 2) - date(2026, 1, 1))
    return Payslip(
        f"{paid.year}-{paid.month:02d}",
        paid,
        (line("FERIAS", "4000", ref="20"), line("ABONO DE FERIAS", "2000", ref="10")),
        SALARY,
        D("27.5"),
        kind=PayslipKind.FERIAS,
        net_total=D("7000"),
        vacation=VacationInfo(leave[0], leave[1], accrual_start, accrual_end),
    )


def test_variable_value_uses_hours_at_todays_rate_and_dsr_as_paid():
    p = folha(
        "2026-02",
        line("BANCO DE HORAS 75%", "999", ref="10"),  # o valor pago não importa: vale hora x salário de hoje
        line("DESCANSO SEMANAL REMUNERADO", "300"),
        line("ADIC NOTURNO HOR. NORMAIS 30%", "1", ref="2"),
        line("DIAS TRABALHADOS", "6000", ref="30"),
    )
    hourly = SALARY / 200  # 30,00
    assert variable_value(p, hourly) == D("10") * 30 * D("1.75") + 300 + 2 * 30 * D("0.3")


def test_average_items_use_the_accrual_window_and_bank_after_last_payslip():
    docs = [
        folha("2025-02", line("DESCANSO SEMANAL REMUNERADO", "100")),  # antes do período
        folha("2025-06", line("DESCANSO SEMANAL REMUNERADO", "200")),
        folha("2025-07"),
    ]
    bank = [("2025-07", D("50")), ("2025-12", D("900")), ("2026-06", D("70"))]  # jul já tem folha; jun/26 fora
    items = average_items(docs, competences(date(2025, 3, 2)), D(30), bank)
    assert [(i.competence, i.value, i.projected) for i in items] == [
        ("2025-06", D("200"), False),
        ("2025-12", D("900"), True),
    ]


def test_vacation_cannot_start_two_days_before_rest_or_holiday():
    assert can_start(date(2027, 6, 9), CAL)  # quarta
    assert not can_start(date(2027, 6, 10), CAL)  # quinta
    assert not can_start(date(2027, 6, 11), CAL)  # sexta
    assert not can_start(date(2027, 6, 12), CAL)  # sábado
    assert not can_start(date(2027, 9, 6), CAL)  # segunda, véspera do feriado de 07/09 (terça)
    assert allowed_starts(date(2027, 6, 7), date(2027, 6, 14), CAL) == [
        date(2027, 6, 7),
        date(2027, 6, 8),
        date(2027, 6, 9),
        date(2027, 6, 14),
    ]


def test_selling_ten_days_pays_abono_without_taxes():
    s = scenario("v", "v", 20, 10, Terms(BASIS, D("600"), date(2026, 8, 3), date(2027, 6, 8), 5, CAL))
    values = {line.label: (line.earning, line.deduction) for line in s.lines}
    assert values["Férias (20 dias)"][0] == D("4000.00")
    assert values["Médias de horas extras (20 dias)"][0] == D("400.00")
    assert values["1/3 de férias"][0] == D("1466.67")
    assert values["Abono: 10 dias vendidos"][0] == D("2200.00")  # (6000 + 600) / 30 x 10
    assert values["1/3 do abono"][0] == D("733.33")
    assert values["INSS"][1] == D("700.00")
    taxable = D("4000") + D("400") + D("1466.67")
    assert s.gross == taxable + D("2200") + D("733.33")
    assert s.deductions == D("700") + values["IR das férias"][1]
    assert s.net == s.gross - s.deductions
    assert (s.leave_end, s.return_day, s.pay_day) == (date(2026, 8, 22), date(2026, 8, 24), date(2026, 7, 29))


def test_thirty_days_has_no_abono():
    s = scenario("t", "t", 30, 0, Terms(BASIS, D("0"), date(2027, 6, 9), date(2028, 6, 8), 2, CAL))
    assert not any("Abono" in line.label for line in s.lines)
    assert s.leave_end == date(2027, 7, 8)
    assert s.latest_start == date(2028, 5, 10)
    assert s.net == s.gross - s.deductions


def test_plan_starts_after_the_next_accrual_period():
    plan = build_plan([folha("2026-03"), recibo()], BASIS, [], CAL, today=date(2026, 5, 1))
    assert plan is not None
    assert (plan.accrual_start, plan.accrual_end) == (date(2026, 3, 2), date(2027, 3, 1))
    assert plan.earliest == date(2027, 3, 2)
    assert plan.deadline == date(2028, 3, 1)
    assert plan.sell_request_until == date(2027, 2, 14)
    assert plan.start == plan.allowed_starts[0] == date(2027, 3, 2)
    assert plan.pay_advance_days == 5
    assert plan.last
    assert (plan.last.days_off, plan.last.sold_days) == (20, 10)
    assert [s.id for s in plan.scenarios] == ["vender", "trinta"]


def test_plan_moves_a_forbidden_start_to_the_next_allowed_day():
    plan = build_plan([folha("2026-03"), recibo()], BASIS, [], CAL, today=date(2026, 5, 1), start=date(2027, 3, 4))
    assert plan is not None
    assert plan.start == date(2027, 3, 8)  # quinta 04/03 -> segunda 08/03
    assert any("não podem começar" in w for w in plan.warnings)


def test_plan_needs_a_vacation_receipt():
    assert build_plan([folha("2026-03")], BASIS, [], CAL, today=date(2026, 5, 1)) is None
