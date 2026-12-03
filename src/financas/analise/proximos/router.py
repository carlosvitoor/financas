from __future__ import annotations

import datetime as dt
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.proximos.service import build
from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api/proximos", tags=["proximos"])


class MonthOut(BaseModel):
    month: str  # "AAAA-MM"
    salary: float  # adiantamento + folha pelo salário-base
    extra: float  # hora extra já confirmada, paga neste mês
    fixed: float  # despesas fixas pela conta
    cards: float  # parcelas já compradas + assinaturas no cartão
    installments: int
    ending: list[str]  # compras cuja última parcela é neste mês
    committed: float
    free: float  # o que sobra depois do que já está comprometido


class ParcelOut(BaseModel):
    name: str
    origin: str
    current: int
    total: int
    amount: float
    remaining_total: float
    ends: str


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class AheadOut(BaseModel):
    today: dt.date
    months: list[MonthOut]
    card_average: float | None  # média das faturas recentes, para comparar com a sobra
    owed: float  # o que ainda falta das compras parceladas
    parcels: list[ParcelOut]
    insights: list[InsightOut]
    warnings: list[str]


@router.get("/resumo", response_model=AheadOut)
def summary(ctx: AppContext = Depends(get_context)) -> AheadOut:
    v = build(ctx, date.today())
    return AheadOut(
        today=v.today,
        months=[
            MonthOut(
                month=m.month,
                salary=float(m.salary),
                extra=float(m.extra),
                fixed=float(m.fixed),
                cards=float(m.cards),
                installments=m.installments,
                ending=list(m.ending),
                committed=float(m.committed),
                free=float(m.free),
            )
            for m in v.months
        ],
        card_average=float(v.card_average) if v.card_average is not None else None,
        owed=float(v.owed),
        parcels=[
            ParcelOut(
                name=p.name,
                origin=p.origin,
                current=p.current,
                total=p.total,
                amount=float(p.amount),
                remaining_total=float(p.remaining_total),
                ends=p.ends,
            )
            for p in v.parcels
        ],
        insights=[InsightOut(tone=i.tone, title=i.title, detail=i.detail) for i in v.insights],
        warnings=v.warnings,
    )
