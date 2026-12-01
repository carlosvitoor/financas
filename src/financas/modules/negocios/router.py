from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.api.deps import get_context
from financas.context import AppContext
from financas.modules.negocios.service import BusinessReport, Party, build

router = APIRouter(prefix="/api/negocios", tags=["negocios"])
D = Decimal


class PartyOut(BaseModel):
    key: str
    name: str
    direction: str
    count: int
    total: float
    last_day: dt.date
    category: str


class MonthOut(BaseModel):
    month: str
    income: float
    cost: float
    result: float


class BusinessOut(BaseModel):
    name: str
    income_category: str
    cost_category: str
    income: float
    cost: float
    result: float
    margin: float | None  # resultado / entradas, em %
    months: list[MonthOut]
    buyers: list[PartyOut]
    suppliers: list[PartyOut]
    buyer_candidates: list[PartyOut]
    supplier_candidates: list[PartyOut]


class SummaryOut(BaseModel):
    year: int
    businesses: list[BusinessOut]
    problems: list[str]


def _f(v: Decimal) -> float:
    return float(round(v, 2))


def _party(p: Party) -> PartyOut:
    return PartyOut(
        key=p.key,
        name=p.name,
        direction=p.direction,
        count=p.count,
        total=_f(p.total),
        last_day=p.last_day,
        category=p.category,
    )


def _business(r: BusinessReport) -> BusinessOut:
    income = sum((v[0] for v in r.months.values()), D(0))
    cost = sum((v[1] for v in r.months.values()), D(0))
    return BusinessOut(
        name=r.business.name,
        income_category=r.business.income_category,
        cost_category=r.business.cost_category,
        income=_f(income),
        cost=_f(cost),
        result=_f(income - cost),
        margin=_f((income - cost) / income * 100) if income else None,
        months=[MonthOut(month=m, income=_f(a), cost=_f(b), result=_f(a - b)) for m, (a, b) in r.months.items()],
        buyers=[_party(p) for p in r.buyers],
        suppliers=[_party(p) for p in r.suppliers],
        buyer_candidates=[_party(p) for p in r.buyer_candidates],
        supplier_candidates=[_party(p) for p in r.supplier_candidates],
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ano: int | None = None, ctx: AppContext = Depends(get_context)) -> SummaryOut:
    year = ano or dt.date.today().year
    reports, problems = build(ctx, year)
    return SummaryOut(year=year, businesses=[_business(r) for r in reports], problems=problems)
