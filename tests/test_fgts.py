from datetime import date
from decimal import Decimal as D

import pytest

from financas.core.calendar import BrazilCalendar
from financas.trabalho.fgts.domain import (
    InformedBalance,
    actual_deposits,
    build_report,
    due_date,
    effective_rate,
    grow,
)
from financas.trabalho.fgts.service import InvalidInputError, parse_money
from financas.trabalho.fgts.store import FgtsStore
from financas.trabalho.holerites.api import Payslip, PayslipKind, PayslipLine
from financas.trabalho.holerites.readers.recibo_portal_rh import parse_payslip_text
from financas.trabalho.salario.domain import BankPayment, build_basis

CAL = BrazilCalendar()


def line(desc, earning="0", deduction="0", ref="0"):
    return PayslipLine("0000", desc, D(ref), D(earning), D(deduction))


def folha(competence, fgts, lines=(), salary="8500.00", base=None):
    year, month = map(int, competence.split("-"))
    return Payslip(
        competence,
        date(year, month, 28),
        tuple(lines),
        D(salary),
        D("27.5"),
        kind=PayslipKind.FOLHA,
        net_total=D("3000"),
        fgts=D(fgts),
        fgts_base=D(base or fgts) / D("0.08"),
    )


def test_parser_reads_fgts_from_incidences():
    text = (
        "RECIBO DE PAGAMENTO DE SALÁRIO Competência: 10/2026\nIncidências\n"
        "Salário Base Sal.Contr.INSS B.Calc.FGTS FGTS do Mês Base Calc.IRRF Faixa IRRF\n"
        "R$  8.500,00 R$  16.200,00 R$  16.200,00 R$  1.296,00 R$  16.200,00 R$ 27.50\n"
    )
    p = parse_payslip_text(text)
    assert (p.fgts_base, p.fgts) == (D("16200.00"), D("1296.00"))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("16.070,83", "16070.83"),
        ("16070,83", "16070.83"),
        ("16070.83", "16070.83"),
        ("16.070", "16070.00"),
        ("R$ 1.234.567,8", "1234567.80"),
    ],
)
def test_parse_money(text, expected):
    assert parse_money(text) == D(expected)


def test_parse_money_rejects_garbage():
    with pytest.raises(InvalidInputError):
        parse_money("abc")


def test_due_date_is_20th_of_next_month_or_previous_business_day():
    assert due_date("2026-10", CAL) == date(2026, 11, 19)  # 20/11 é feriado (Consciência Negra)
    assert due_date("2026-12", CAL) == date(2027, 1, 20)
    assert due_date("2025-06", CAL) == date(2025, 7, 18)  # 20/07/2025 é domingo


def test_deposits_group_by_competence_and_split_bank():
    out = folha(
        "2026-10",
        "1296.00",
        [
            line("DIAS TRABALHADOS", "8500.00"),
            line("BANCO DE HORAS 75%", "6500.00"),
            line("DESCANSO SEMANAL REMUNERADO", "1200.00"),
        ],
    )
    decimo = Payslip(
        "2026-07",
        date(2026, 7, 1),
        (),
        D("8500.00"),
        None,
        kind=PayslipKind.DECIMO_TERCEIRO,
        net_total=D("4250.00"),
        fgts=D("340.00"),
    )
    jul = folha("2026-07", "680.00")
    deposits = actual_deposits([out, decimo, jul], CAL)
    assert [d.competence for d in deposits] == ["2026-07", "2026-10"]
    assert dict(deposits[0].parts) == {"salario": D("680.00"), "13": D("340.00")}
    assert dict(deposits[1].parts) == {"salario": D("680.00"), "banco_horas": D("616.00")}


def test_effective_rate_reproduces_the_informed_balance():
    docs = [folha(f"2026-{m:02d}", "680.00") for m in range(1, 11)]
    deposits = actual_deposits(docs, CAL)
    anchor = InformedBalance(date(2026, 11, 27), D("6920.00"))
    rate = effective_rate(deposits, anchor)
    assert rate is not None
    assert D("0") < rate < D("0.02")
    start = min(d.due for d in deposits).replace(day=1)
    assert abs(grow(D(0), start, anchor.day, deposits, rate) - anchor.balance) < D("0.01")


def test_balance_below_deposits_warns_about_withdrawal():
    docs = [folha(f"2026-{m:02d}", "680.00") for m in range(1, 11)]
    report = build_report(
        docs, [InformedBalance(date(2026, 11, 27), D("1000"))], build_basis(docs, 2026), date(2026, 11, 27), CAL
    )
    assert report.monthly_rate is None
    assert "saque" in report.warnings[0]


def test_report_projects_until_year_end():
    first = Payslip(
        "2026-07",
        date(2026, 7, 1),
        (line("1a PARCELA 13o SALARIO", "4250.00", ref="12"),),
        D("8500.00"),
        None,
        kind=PayslipKind.DECIMO_TERCEIRO,
        net_total=D("4250.00"),
        fgts=D("340.00"),
        fgts_base=D("4250.00"),
    )
    docs = [*(folha(f"2026-{m:02d}", "680.00") for m in range(1, 11)), first]
    basis = build_basis(docs, 2026)
    anchor = InformedBalance(date(2026, 11, 27), D("7015.00"))
    bank = [BankPayment(date(2026, 12, 30), D("1000"), "banco")]
    report = build_report(docs, [anchor], basis, date(2026, 11, 27), CAL, bank)
    projected = [d for d in report.deposits if d.projected]
    assert [d.competence for d in projected] == ["2026-11", "2026-12"]
    assert dict(projected[1].parts)["banco_horas"] == D("80.00")
    assert "13" in dict(projected[1].parts)  # 2ª parcela do 13º entra em dezembro
    assert report.estimate_today == D("7015.00")
    # 31/12: + depósito de novembro (vence 18/12) + juros de 10/12; dezembro só cai em janeiro
    assert D("7015") + D("680.00") < report.estimate_year_end < D("7015") + D("680.00") + D("60")
    assert report.pending_after_year == projected[1].amount


def test_store_replaces_same_day(tmp_path):
    store = FgtsStore(tmp_path / "fgts.json")
    store.save(InformedBalance(date(2026, 11, 27), D("100")))
    store.save(InformedBalance(date(2026, 10, 1), D("50")))
    saved = store.save(InformedBalance(date(2026, 11, 27), D("200")))
    assert [(b.day, b.balance) for b in saved] == [(date(2026, 10, 1), D("50")), (date(2026, 11, 27), D("200"))]
    assert store.load() == saved


def test_fgts_endpoints(tmp_path):
    from test_api import make_client

    client = make_client(tmp_path)
    assert client.get("/api/fgts/resumo").status_code == 422  # sem holerites
    bad = client.post("/api/fgts/saldo", json={"balance": "xyz"})
    assert bad.status_code == 422
