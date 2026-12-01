from __future__ import annotations

import datetime as dt
import math
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.economia.service import Report, Settings, SettingsStore, build
from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError

router = APIRouter(prefix="/api/economia", tags=["economia"])
D = Decimal


class LineOut(BaseModel):
    label: str
    monthly: float
    detail: str = ""


class PlaceOut(BaseModel):
    name: str
    monthly: float


class CategoryOut(BaseModel):
    category: str
    group: str
    kind: str
    monthly: float
    share: float  # % da renda
    trend: float | None  # % de variação dos últimos 3 meses
    places: list[PlaceOut]


class CutOut(BaseModel):
    category: str
    group: str
    monthly: float
    target: float
    saving: float
    action: str
    trend: float | None
    places: list[PlaceOut]
    in_plan: bool
    cumulative: float  # economia acumulada até este corte (na ordem do plano)


class RuleOut(BaseModel):
    kind: str  # necessidades | desejos | não identificado | sobra
    monthly: float
    share: float  # % da renda
    ideal: float | None  # % recomendado (50 / 30 / 20)


class ReserveOut(BaseModel):
    months: int
    essential_monthly: float
    target: float
    now: float
    missing: float
    contribution: float  # quanto guardar por mês (a meta)
    months_to_goal: int | None
    saved_in_period: float  # o que foi para os cofrinhos (líquido) no período, pelo extrato


class SummaryOut(BaseModel):
    period: str  # base da renda (ex.: jan a out/2026)
    months: int
    spend_period: str  # base dos gastos (os últimos meses, ex.: ago a out/2026)
    spend_months: int
    income: list[LineOut]
    income_total: float
    extras: list[LineOut]
    extras_total: float
    business: float | None
    business_lines: list[LineOut] = []
    variable: list[LineOut] = []  # renda variável (não entra no orçamento)
    variable_total: float = 0.0
    spending: float
    leftover: float
    leftover_share: float | None
    ended: list[LineOut]
    rule: list[RuleOut]
    goal_pct: float
    goal: float
    gap: float  # quanto falta por mês para a meta (0 se já atinge)
    cuts: list[CutOut]
    plan_total: float
    leftover_after_plan: float
    categories: list[CategoryOut]
    reserve: ReserveOut
    problems: list[str]


class ConfigIn(BaseModel):
    goal_pct: float | None = None
    reserve_months: int | None = None
    reserve_now: float | None = None


class SavedOut(BaseModel):
    message: str


MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _f(v: Decimal) -> float:
    return float(round(v, 2))


def _places(places) -> list[PlaceOut]:
    return [PlaceOut(name=n, monthly=_f(v)) for n, v in places]


def present(r: Report) -> SummaryOut:
    income = r.income_total
    pct = lambda v: _f(v / income * 100) if income else 0.0  # noqa: E731
    goal = income * r.settings.goal_pct / 100
    leftover = r.leftover
    gap = max(goal - leftover, D(0))
    cumulative, cuts = D(0), []
    for c in r.cuts:
        if c.in_plan:
            cumulative += c.saving
        cuts.append(
            CutOut(
                category=c.category,
                group=c.group,
                monthly=_f(c.monthly),
                target=_f(c.target),
                saving=_f(c.saving),
                action=c.action,
                trend=_f(c.trend * 100) if c.trend is not None else None,
                places=_places(c.places),
                in_plan=c.in_plan,
                cumulative=_f(cumulative) if c.in_plan else 0.0,
            )
        )
    plan_total = sum((c.saving for c in r.cuts if c.in_plan), D(0))
    needs, wants, unknown = r.share("necessidade"), r.share("desejo"), r.share("não identificado")
    essential = needs
    target = essential * r.settings.reserve_months
    missing = max(target - r.settings.reserve_now, D(0))
    contribution = goal if goal > 0 else D(0)
    first, last = r.months[0] if r.months else "", r.months[-1] if r.months else ""
    period = f"{MONTHS[int(first[5:]) - 1]} a {MONTHS[int(last[5:]) - 1]}/{last[:4]}" if r.months else ""
    rf, rl = (r.recent[0], r.recent[-1]) if r.recent else ("", "")
    spend_period = f"{MONTHS[int(rf[5:]) - 1]} a {MONTHS[int(rl[5:]) - 1]}/{rl[:4]}" if r.recent else ""
    return SummaryOut(
        period=period,
        months=len(r.months),
        spend_period=spend_period,
        spend_months=len(r.recent),
        income=[LineOut(label=i.label, monthly=_f(i.monthly), detail=i.detail) for i in r.income],
        income_total=_f(income),
        extras=[LineOut(label=i.label, monthly=_f(i.monthly)) for i in r.extras],
        extras_total=_f(sum((i.monthly for i in r.extras), D(0))),
        business=_f(r.business) if r.business is not None else None,
        business_lines=[LineOut(label=b.label, monthly=_f(b.monthly), detail=b.detail) for b in r.business_lines],
        variable=[LineOut(label=v.label, monthly=_f(v.monthly), detail=v.detail) for v in r.variable],
        variable_total=_f(r.variable_total),
        spending=_f(r.spending),
        leftover=_f(leftover),
        leftover_share=pct(leftover) if income else None,
        ended=[LineOut(label=e.label, monthly=_f(e.monthly), detail=e.detail) for e in r.ended],
        rule=[
            RuleOut(kind="necessidades", monthly=_f(needs), share=pct(needs), ideal=50),
            RuleOut(kind="desejos", monthly=_f(wants), share=pct(wants), ideal=30),
            RuleOut(kind="não identificado", monthly=_f(unknown), share=pct(unknown), ideal=None),
            RuleOut(kind="sobra", monthly=_f(leftover), share=pct(leftover), ideal=float(r.settings.goal_pct)),
        ],
        goal_pct=float(r.settings.goal_pct),
        goal=_f(goal),
        gap=_f(gap),
        cuts=cuts,
        plan_total=_f(plan_total),
        leftover_after_plan=_f(leftover + plan_total),
        categories=[
            CategoryOut(
                category=c.category,
                group=c.group,
                kind=c.kind,
                monthly=_f(c.monthly),
                share=pct(c.monthly),
                trend=_f(c.trend * 100) if c.trend is not None else None,
                places=_places(c.places),
            )
            for c in r.categories
        ],
        reserve=ReserveOut(
            months=r.settings.reserve_months,
            essential_monthly=_f(essential),
            target=_f(target),
            now=_f(r.settings.reserve_now),
            missing=_f(missing),
            contribution=_f(contribution),
            months_to_goal=math.ceil(missing / contribution)
            if contribution > 0 and missing > 0
            else (0 if missing == 0 else None),
            saved_in_period=_f(r.saved_in_period),
        ),
        problems=r.problems,
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    return present(build(ctx, dt.date.today()))


@router.post("/config", response_model=SavedOut)
def config(body: ConfigIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    store = SettingsStore(ctx.settings.sources.processed / "economia.json")
    s: Settings = store.load()
    if body.goal_pct is not None:
        if not 0 <= body.goal_pct <= 80:
            raise InvalidFileError("A meta precisa ficar entre 0% e 80% do salário.")
        s.goal_pct = D(str(body.goal_pct))
    if body.reserve_months is not None:
        if not 1 <= body.reserve_months <= 24:
            raise InvalidFileError("A reserva precisa ficar entre 1 e 24 meses.")
        s.reserve_months = body.reserve_months
    if body.reserve_now is not None:
        if body.reserve_now < 0:
            raise InvalidFileError("O valor guardado não pode ser negativo.")
        s.reserve_now = D(str(body.reserve_now))
    store.save(s)
    return SavedOut(message="Salvo.")
