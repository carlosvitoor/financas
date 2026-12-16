from decimal import Decimal as D

from financas.analise.apartamento.domain import Month, Terms, build_target, loan_for

TERMS = Terms(D(400000), D("0.20"), D("0.05"), D("0.105"), 420, D("0.30"), D(150))


def test_loan_is_capped_by_income_and_ready_when_savings_pay_down_and_costs():
    months = [Month("2028-01", D(60000), D(30000)), Month("2028-02", D(90000), D(40000))]
    t = build_target(TERMS, D(9000), months)
    assert t.max_payment == D(2550)
    assert t.loan.payment == D("2550.00")
    assert t.loan.amount < D(320000)  # a renda limita antes dos 80%
    assert t.costs == D(20000)
    assert t.ready == "2028-02"


def test_costs_must_come_from_savings_not_fgts():
    t = build_target(TERMS, D(20000), [Month("2028-01", D(10000), D(200000))])
    assert t.loan.amount == D(320000)  # renda alta: limite é a entrada de 20%
    assert t.ready is None  # FGTS cobre a entrada, mas as taxas são só em dinheiro


def test_first_payment_split_between_interest_and_principal():
    loan = loan_for(D(300000), TERMS)
    assert loan.first_interest + loan.first_principal == loan.payment
    assert loan.first_interest > loan.first_principal
