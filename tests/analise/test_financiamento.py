from datetime import date
from decimal import Decimal as D

from financas.analise.financiamento.domain import Contract, Paid, plan_extras, run, track
from financas.analise.financiamento.store import FinancingStore


def test_without_extras_lasts_the_whole_term_and_extras_shorten_it():
    base = run(D(300000), D("0.105"), 420)
    faster = run(D(300000), D("0.105"), 420, plan_extras(420, D(8500), 24, D(17000)))
    assert base.months == 420
    assert faster.payment == base.payment  # reduz prazo, não a parcela
    assert faster.months < 200
    assert faster.interest < base.interest
    assert faster.balances[-1] == 0


def test_tracking_counts_saved_interest_and_cut_months(tmp_path):
    store = FinancingStore(tmp_path / "f.json")
    contract = Contract(date(2028, 9, 10), D(300000), D("0.105"), 420)
    store.save_contract(contract)
    store.add(Paid(date(2029, 9, 20), D(20000)))
    assert store.contract() == contract
    t = track(contract, store.paid(), date(2029, 10, 15))
    assert t.elapsed == 13
    assert t.cut > 0
    assert t.saved > 0
    assert t.balance < D(280000)
    store.remove(0)
    assert store.paid() == []
