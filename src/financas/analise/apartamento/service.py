"""Busca no plano o cofrinho e o FGTS de cada mês, no holerite a renda bruta e nas fixas a moradia de hoje."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from statistics import median

from financas.analise.apartamento.domain import Target, Terms, build_target, months_from
from financas.analise.patrimonio.api import cash_now
from financas.analise.plano.api import build_plan_report
from financas.gastos.api import fixed_expenses
from financas.trabalho.api import base_salary

ZERO = Decimal(0)


@dataclass
class Report:
    target: Target | None
    housing_now: Decimal  # aluguel + condomínio de hoje
    rent_now: Decimal  # só o aluguel (o que não volta)
    condo_after: Decimal
    saving_now: Decimal  # quanto o plano guarda num mês comum (sem extras)
    problems: list[str] = field(default_factory=list)
    savings_today: Decimal | None = None  # cofrinho de hoje (a mesma fonte de todas as telas)
    fgts_today: Decimal | None = None


def build(ctx, today: date) -> Report:
    cfg = ctx.settings.apartamento
    problems: list[str] = []
    fixed = {i.name: i.monthly for i in fixed_expenses(ctx, today).items}
    housing = {n: fixed.get(n, ZERO) for n in cfg.housing}
    report = build_plan_report(ctx, today)
    plan = report.plan
    goals = [m.goal for m in plan.months]
    saving = Decimal(str(median(goals))) if goals else ZERO
    gross = base_salary(ctx)
    if not cfg.price:
        problems.append("Sem meta: informe o preço do apartamento em config/settings.json (apartamento.price).")
    if gross is None:
        problems.append("Sem holerite de folha com salário-base: o banco usa a renda bruta para aprovar.")
    target = None
    if cfg.price and gross:
        terms = Terms(cfg.price, cfg.down_min, cfg.costs, cfg.rate_year, cfg.months, cfg.income_share, cfg.insurance)
        competences = [m.competence for m in plan.months]
        savings = {c: plan.savings_end(c) or ZERO for c in competences}
        target = build_target(terms, gross, months_from(competences, savings, plan.fgts))
    cash = cash_now(ctx, today)
    report = Report(target, sum(housing.values(), ZERO), housing.get(cfg.housing[0], ZERO), cfg.condo, saving, problems)
    report.savings_today, report.fgts_today = cash.savings, cash.fgts
    return report
