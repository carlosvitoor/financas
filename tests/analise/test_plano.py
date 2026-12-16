from datetime import date
from decimal import Decimal as D

from financas.analise.plano.domain import Budget, Income, Parcel, Savings, build_plan, fgts_by_month

SALARY = {"2027-01": (date(2027, 1, 15), D(6000)), "2027-02": (date(2027, 2, 12), D(6000))}
BUDGET = Budget(D(3000), (Parcel(D(500), "2027-01"),), D(1200))


def test_leftover_of_salary_goes_on_advance_day_and_extras_on_their_day():
    extra = Income(date(2027, 2, 26), "Hora extra", D(800))
    plan = build_plan(["2027-01", "2027-02"], SALARY, BUDGET, [extra], Savings({}, None, date(2027, 1, 1)))
    jan, feb = plan.months
    assert (jan.parcels, jan.leftover, jan.goal) == (D(500), D(1300), D(1300))
    assert [(t.day, t.amount) for t in feb.transfers] == [(date(2027, 2, 12), D(1800)), (date(2027, 2, 26), D(800))]
    assert plan.total == D(3900)


def test_saved_counts_only_from_plan_start_and_only_months_already_read():
    savings = Savings({"2027-01": D(1000)}, date(2027, 1, 20), date(2027, 1, 10))
    jan, feb = build_plan(["2027-01", "2027-02"], SALARY, BUDGET, [], savings).months
    assert (jan.saved, jan.read_until) == (D(1000), date(2027, 1, 20))
    assert feb.saved is None  # o extrato de fevereiro ainda não chegou


def test_when_salary_does_not_cover_nothing_is_saved_from_it():
    tight = Budget(D(5000), (), D(1500))
    (jan,) = build_plan(["2027-01"], SALARY, tight, [], Savings({}, None, date(2027, 1, 1))).months
    assert jan.leftover == D(-500)
    assert jan.goal == 0


def test_savings_and_fgts_grow_month_by_month():
    plan = build_plan(["2027-01", "2027-02"], SALARY, BUDGET, [], Savings({}, None, date(2027, 1, 1)))
    plan.savings_start, plan.known_until = D(10000), date(2026, 12, 31)
    assert (plan.savings_end("2027-01"), plan.savings_end("2027-02")) == (D(11300), D(13100))
    fgts = fgts_by_month(["2027-01", "2027-02"], D(1000), D("0.01"), D(100), {"2027-01": D(300)})
    assert fgts == {"2027-01": D("1310.00"), "2027-02": D("1423.10")}
