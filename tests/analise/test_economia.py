from decimal import Decimal as D

from financas.analise.economia.budget import CUTS, CategoryUse, Cut
from financas.analise.economia.router import present
from financas.analise.economia.service import Line, Report
from financas.analise.economia.store import Settings


def report(leftover_cuts=(("Uber", "500", "0.30"), ("Delivery", "200", "0.40"))):
    cats = [
        CategoryUse("Aluguel", "Moradia", "necessidade", D("1500")),
        *[CategoryUse(c, "Locomoção", "desejo", D(v)) for c, v, _ in leftover_cuts],
    ]
    cuts = [Cut(c, "Locomoção", D(v), D(v) * (1 - D(r)), D(v) * D(r), "", [], None) for c, v, r in leftover_cuts]
    r = Report(
        ["2026-01", "2026-02"],
        Settings(goal_pct=D(20), reserve_months=6, reserve_now=D("1000")),
        [Line("Salário", D("3000"))],
        [],
        None,
        sum((c.monthly for c in cats), D(0)),
        [],
        cats,
        cuts,
        D(0),
        [],
    )
    gap, acc = D("3000") * D("0.2") - r.leftover, D(0)
    for cut in sorted(r.cuts, key=lambda x: -x.saving):
        if acc >= gap:
            break
        cut.in_plan, acc = True, acc + cut.saving
    return r


def test_everything_is_monthly_and_adds_up():
    out = present(report())
    assert (out.income_total, out.spending, out.leftover) == (3000.0, 2200.0, 800.0)
    rule = {r.kind: r for r in out.rule}
    assert (rule["necessidades"].share, rule["desejos"].share, rule["sobra"].share) == (50.0, 23.33, 26.67)
    assert out.goal == 600.0
    assert out.gap == 0.0
    assert out.reserve.target == 9000.0
    assert out.reserve.missing == 8000.0
    assert out.reserve.months_to_goal == 14


def test_plan_takes_the_biggest_savings_until_the_goal():
    r = report((("Uber", "1500", "0.30"), ("Delivery", "800", "0.40"), ("Apostas", "100", "1.00")))
    out = present(r)
    assert out.leftover == -900.0
    assert out.gap == 1500.0
    plan = [c.category for c in out.cuts if c.in_plan]
    assert plan == ["Uber", "Delivery", "Apostas"]
    assert out.plan_total == 870.0
    assert CUTS["Apostas"][0] == 1


def test_stopped_only_for_wants_and_debts():
    from datetime import date

    from financas.analise.economia.budget import stopped as _stopped

    seen = {
        "Apostas": date(2026, 9, 16),
        "Celular": date(2026, 10, 7),
        "Uber": date(2026, 11, 15),
        "Empréstimos": date(2026, 3, 9),
    }
    last = date(2026, 11, 27)
    assert _stopped("Apostas", "Apostas", "desejo", seen, last)  # 72 dias sem apostar
    assert not _stopped("Uber", "Locomoção", "desejo", seen, last)
    assert not _stopped("Celular", "Moradia", "necessidade", seen, last)  # conta atrasada não é "parou"
    assert _stopped("Empréstimos", "Dívidas e taxas", "necessidade", seen, last)


def test_budget_fits_the_salary_keeping_needs():
    from financas.analise.economia.budget import budget

    cats = [
        CategoryUse("Aluguel", "Moradia", "necessidade", D("2000")),
        CategoryUse("Apostas", "Apostas", "desejo", D("200")),
        CategoryUse("Bares e restaurantes", "Alimentação", "desejo", D("1000")),
        CategoryUse("Streaming e música", "Assinaturas", "desejo", D("100")),
        CategoryUse("Sem categoria", "Sem categoria", "não identificado", D("500")),
    ]
    out = {c.category: c for c in budget(cats, D("3000"))}
    assert "Aluguel" not in out  # necessidade fica como está
    assert out["Apostas"].target == 0  # corta tudo
    assert sum(c.target for c in out.values()) <= D("1000.01")  # 3000 - 2000 de necessidades
    assert out["Streaming e música"].target / 100 > out["Bares e restaurantes"].target / 1000  # assinatura corta menos
    fits = {c.category: c for c in budget(cats, D("5000"))}
    assert all(c.saving == 0 for c in fits.values())  # já cabe: nada a cortar
