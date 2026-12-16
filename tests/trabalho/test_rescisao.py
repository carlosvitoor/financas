from datetime import date
from decimal import Decimal as D

from financas.core.calendar import BrazilCalendar
from financas.trabalho.holerites.api import Payslip, PayslipKind, PayslipLine, VacationInfo
from financas.trabalho.rescisao.domain import (
    Fgts,
    build_termination,
    inss,
    period_avos,
    service_length,
    year_avos,
)
from financas.trabalho.salario.api import Basis

CAL = BrazilCalendar()
SALARY = D("6000.00")
BASIS = Basis(SALARY, D("700.00"), D("0.4"), D("20.00"), 2026)
FGTS = Fgts(D("10000"), D("480"))


def line(desc, earning="0", deduction="0", ref="0"):
    return PayslipLine("0000", desc, D(ref), D(earning), D(deduction))


def folha(competence):
    year, month = map(int, competence.split("-"))
    return Payslip(competence, date(year, month, 28), (line("DIAS TRABALHADOS", "6000", ref="30"),), SALARY, D("27.5"))


def recibo():
    """Férias do período 01/03/2025 a 28/02/2026: 20 dias + 10 vendidos."""
    return Payslip(
        "2026-04",
        date(2026, 4, 1),
        (line("FERIAS", "4000", ref="20"), line("ABONO DE FERIAS", "2000", ref="10")),
        SALARY,
        D("27.5"),
        kind=PayslipKind.FERIAS,
        vacation=VacationInfo(date(2026, 4, 6), date(2026, 4, 25), date(2025, 3, 1), date(2026, 2, 28)),
    )


def primeira_parcela():
    return Payslip(
        "2026-07",
        date(2026, 7, 1),
        (line("1a PARCELA 13o SALARIO", "3000", ref="12"),),
        SALARY,
        D("0"),
        kind=PayslipKind.DECIMO_TERCEIRO,
        gross_total=D("3000"),
        net_total=D("3000"),
    )


DOCS = [*(folha(f"2026-{m:02d}") for m in range(1, 12)), recibo(), primeira_parcela()]


def test_avos_count_months_with_15_days_or_more():
    assert year_avos(date(2025, 3, 1), date(2026, 12, 14), 2026) == 11  # dezembro com 14 dias não conta
    assert year_avos(date(2025, 3, 1), date(2026, 12, 15), 2026) == 12
    assert year_avos(date(2026, 6, 20), date(2026, 12, 31), 2026) == 6  # junho com 11 dias não conta
    assert period_avos(date(2026, 3, 1), date(2026, 9, 14)) == 6
    assert period_avos(date(2026, 3, 1), date(2026, 9, 15)) == 7


def test_service_length_counts_full_years_and_months():
    assert service_length(date(2025, 3, 1), date(2026, 12, 14)) == (1, 9)
    assert service_length(date(2025, 3, 15), date(2026, 3, 14)) == (0, 11)


def test_inss_is_progressive_and_stops_at_the_payslip_ceiling():
    assert inss(D("1621.00"), D("988.07")) == D("121.58")
    assert inss(D("20000"), D("988.07")) == D("988.07")


def _option(result, sid):
    return next(o for o in result.options if o.id == sid)


def _value(option, start):
    return next(x.earning or x.deduction for x in option.lines if x.label.startswith(start))


def test_resigning_today_pays_balance_13th_and_vacation_and_keeps_fgts():
    t = build_termination(DOCS, BASIS, FGTS, D("1000"), CAL, date(2026, 12, 14))
    o = _option(t, "pedido")
    assert t.admission == date(2025, 3, 1)
    assert t.pay_until == date(2026, 12, 24)
    assert _value(o, "Saldo de salário") == D("2800.00")  # 6000 / 30 x 14
    assert _value(o, "Banco de horas") == D("1000.00")
    assert _value(o, "13º de 2026 (11/12)") == D("5500.00") - D("3000")
    assert _value(o, "Férias proporcionais (9/12)") == D("4500.00")  # mar a nov
    assert _value(o, "1/3 das férias proporcionais") == D("1500.00")
    assert _value(o, "Aviso prévio não cumprido") == SALARY
    assert not any(x.label.startswith("Adiantamento") for x in o.lines)  # o dia 15 ainda não chegou
    assert o.net == o.gross - o.deductions
    assert o.net_if_waived == o.net + SALARY
    assert o.fgts_withdraw == 0
    assert o.fgts_fine == 0
    assert o.fgts_total == D("10480") + (D("2800") + D("1000") + D("2500")) * D("0.08")


def test_fired_without_cause_gets_notice_projection_and_fgts_with_fine():
    t = build_termination(DOCS, BASIS, FGTS, D("0"), CAL, date(2026, 12, 14))
    o = _option(t, "demissao")
    assert o.notice_days == 33  # 30 + 3 por 1 ano completo
    assert o.contract_end == date(2027, 1, 16)
    assert _value(o, "Aviso prévio indenizado") == D("6600.00")
    assert _value(o, "13º de 2026 (12/12)") == D("6000") - D("3000")
    assert _value(o, "13º de 2027 (1/12)") == D("500.00")
    assert _value(o, "Férias proporcionais (11/12)") == D("5500.00")  # mar a dez + 16 dias de janeiro
    untaxed = {x.label.split(" (")[0] for x in o.lines if x.earning and not x.taxed}
    assert untaxed == {"Aviso prévio indenizado", "Férias proporcionais", "1/3 das férias proporcionais"}
    deposit = (D("2800") + D("6600") + D("3000") + D("500")) * D("0.08")
    assert o.fgts_total == D("10480") + deposit
    assert o.fgts_fine == (o.fgts_total * D("0.4")).quantize(D("0.01"))
    assert o.fgts_withdraw == o.fgts_total + o.fgts_fine


def test_advance_already_received_is_deducted_after_the_15th():
    t = build_termination(DOCS, BASIS, FGTS, D("0"), CAL, date(2026, 12, 16))
    o = _option(t, "pedido")
    assert _value(o, "Adiantamento do mês") == D("2400.00")


def test_vacation_not_taken_is_paid_as_owed():
    receipt = recibo()
    only_20 = Payslip(
        receipt.competence,
        receipt.paid_on,
        (line("FERIAS", "4000", ref="20"),),
        SALARY,
        D("27.5"),
        kind=PayslipKind.FERIAS,
        vacation=receipt.vacation,
    )
    docs = [d for d in DOCS if d.kind is not PayslipKind.FERIAS] + [only_20]
    o = _option(build_termination(docs, BASIS, FGTS, D("0"), CAL, date(2026, 12, 14)), "pedido")
    assert _value(o, "Férias vencidas (10 dias)") == D("2000.00")
    assert _value(o, "1/3 das férias vencidas") == D("666.67")
