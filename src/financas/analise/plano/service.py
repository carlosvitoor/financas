"""Busca nos outros módulos o que o plano usa: salário, entradas extras, fixas, parcelas, cofrinho e benefícios."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal

from financas.analise.patrimonio.api import (
    Pay,
    cash_now,
    cash_steps,
    extra_income_events,
    normal_month,
    salary_events,
    savings_at,
    savings_moves,
)
from financas.analise.plano.domain import Budget, Income, Parcel, Plan, Savings, Transfer, build_plan, fgts_by_month
from financas.core import months
from financas.core.errors import AppError
from financas.core.payroll import payday
from financas.gastos.api import benefit_months, fixed_expenses, load_account
from financas.trabalho.api import fgts_service

D = Decimal


@dataclass
class PlanReport:
    today: date
    plan: Plan
    benefit: dict[str, list[tuple[str, Decimal]]]  # competência -> [(categoria, saldo do mês)]
    problems: list[str] = field(default_factory=list)


def _month_end(competence: str) -> date:
    first = date(int(competence[:4]), int(competence[5:]), 1)
    return months.month_start(first, 1) - timedelta(days=1)


def _fgts(ctx, span: list[str], today: date, problems: list[str]) -> dict[str, Decimal]:
    """FGTS de hoje em diante: só os meses a partir do atual (o passado fica com o saldo de hoje)."""
    try:
        r = fgts_service(ctx).report()
    except AppError:
        problems.append("Sem FGTS: informe o saldo na tela FGTS.")
        return {}
    now = f"{today:%Y-%m}"
    rate, deposit = r.monthly_rate or D(0), r.regular_deposit or D(0)
    pending = {months.shift(now, 1): r.pending_after_year} if r.pending_after_year else {}
    ahead = [c for c in span if c > now]
    out = {c: r.estimate_today for c in span if c <= now}
    return out | fgts_by_month(ahead, r.estimate_today, rate, deposit, pending)


def build(ctx, today: date) -> PlanReport:
    cfg = ctx.settings.plano
    since = cfg.start or today
    first = f"{since:%Y-%m}"
    last = cfg.until or months.shift(first, 11)
    span = months.span(first, last)
    after, until = date(since.year, since.month, 1) - timedelta(days=1), _month_end(last)
    problems: list[str] = []

    salary, extras = _incomes(ctx, after, until)
    for c in span:
        day, net = salary.get(c, (None, D(0)))
        if not net:
            problems.append(f"Sem salário previsto para {c[5:]}/{c[:4]}: falta holerite.")
        salary[c] = (day or date(int(c[:4]), int(c[5:]), 15), net)
    for e in cfg.estimates:
        y, m = int(e.month[:4]), int(e.month[5:])
        day = date(y, m, e.day) if e.day else payday(y, m, ctx.calendar, ctx.settings.payroll.december_payday)
        extras.append(Income(day, e.label, e.amount, estimate=True))

    report = fixed_expenses(ctx, today)
    fixed = sum((i.monthly for i in report.items if not i.hidden), D(0))
    fixed_by = _fixed_by_month(report.items, span)
    paid = _already_paid(ctx, report, today)
    fixed_by = {c: v - paid.get(c, D(0)) for c, v in fixed_by.items()}
    parcels = tuple(Parcel(p.amount, p.ends) for p in report.parcels)

    loaded, _ = load_account(ctx)
    read_until = max((s.end for s in loaded.statements), default=None)
    saved: dict[str, Decimal] = defaultdict(D)
    for day, amount in savings_moves(ctx, today):  # depois do saldo informado (a data de corte)
        if day >= since:
            saved[f"{day:%Y-%m}"] += amount

    plan = build_plan(
        span, salary, Budget(fixed, parcels, cfg.daily, fixed_by), extras, Savings(dict(saved), read_until, since)
    )
    _use_cash_steps(ctx, plan, today)
    start = savings_at(ctx, today, since)
    if start:
        plan.savings_start, plan.known_until = start
    plan.fgts = _fgts(ctx, span, today, problems)
    benefit = {
        u.competence: [(s.label, s.left) for s in u.slots if s.left > 0] for u in benefit_months(ctx, first, len(span))
    }
    return PlanReport(today, plan, benefit, problems)


def _use_cash_steps(ctx, plan, today: date) -> None:
    """Mês de hoje: as idas ao cofrinho (e os resgates) são as da lista do Início, que segue as entradas reais."""
    current = f"{today:%Y-%m}"
    _, steps = cash_steps(ctx, today)
    for i, m in enumerate(plan.months):
        if m.competence != current:
            continue
        moves = [Transfer(st.flow.day, st.flow.label, st.save, False) for st in steps if st.save > 0]
        moves += [
            Transfer(st.flow.day, f"Tirar do cofrinho: {st.flow.label}", -st.withdraw, False)
            for st in steps
            if st.withdraw > 0
        ]
        plan.months[i] = replace(
            m, cash=tuple(sorted((t for t in moves if f"{t.day:%Y-%m}" == current), key=lambda t: t.day))
        )


def _incomes(ctx, after: date, until: date) -> tuple[dict[str, tuple[date | None, Decimal]], list[Income]]:
    """Salário de cada mês (dia do adiantamento, líquido) e as entradas extras."""
    salary: dict[str, tuple[date | None, Decimal]] = {}
    extras: list[Income] = []
    for e in salary_events(ctx, after, until, []) + extra_income_events(ctx, after, until):
        c = f"{e.day:%Y-%m}"
        if e.pay is Pay.EXTRA:
            extras.append(Income(e.day, e.label, e.amount))
            continue
        day, net = salary.get(c, (None, D(0)))
        salary[c] = (e.day if e.pay is Pay.ADVANCE else day, net + e.amount)
    normal = normal_month(ctx, after.year)
    for c, (day, net) in salary.items():
        if day is None and normal:  # o adiantamento do mês já caiu e saiu da previsão: continua sendo salário dele
            salary[c] = (None, net + normal[0])
    return salary, extras


def _already_paid(ctx, report, today: date) -> dict[str, Decimal]:
    """Assinaturas da fatura aberta que você já pagou adiantado: não saem de novo no mês em que ela vence."""
    out: dict[str, Decimal] = defaultdict(D)
    for b in cash_now(ctx, today).open_bills:
        c, origin = f"{b.due:%Y-%m}", f"Cartão {b.bank}"
        usual = sum((i.monthly for i in report.items if not i.hidden and i.origins and i.origins[0] == origin), D(0))
        usual += sum((p.amount for p in report.parcels if p.origin == origin and p.ends >= c), D(0))
        if c > f"{today:%Y-%m}":
            out[c] += max(usual - b.certain, D(0))
    return out


def _fixed_by_month(items, span) -> dict[str, Decimal]:
    """Fixas de cada mês: contas que mudam de mês para mês (sessões semanais) com o valor daquele mês."""
    out = {}
    for c in span:
        total = D(0)
        for i in items:
            if not i.hidden:
                total += {f"{due:%Y-%m}": v for due, _, v in i.schedule}.get(c, i.monthly)
        out[c] = total
    return out
