from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError
from financas.modules.fixas.service import FixedReport, FixedStore, build

router = APIRouter(prefix="/api/fixas", tags=["fixas"])
D = Decimal


class PayerOut(BaseModel):
    id: str
    name: str
    origin: str


class FixedOut(BaseModel):
    id: str
    name: str
    category: str
    origins: list[str]
    hows: list[str]
    payers: list[PayerOut]
    monthly: float
    months: int
    window: int
    last_day: dt.date
    source: str
    hidden: bool
    history: list[float]  # um valor por mês de SummaryOut.months
    low: float | None  # menor e maior valor pago nos meses com cobrança
    high: float | None


class ParcelOut(BaseModel):
    name: str
    origin: str
    current: int
    total: int
    amount: float
    remaining: int
    remaining_total: float
    ends: str


class CandidateOut(BaseModel):
    id: str
    name: str
    origin: str
    category: str
    total: float
    months: int
    last_day: dt.date


class GroupOut(BaseModel):
    label: str
    value: float
    count: int


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class SummaryOut(BaseModel):
    today: dt.date
    fixed_month: float  # despesas fixas por mês (sem parcelas)
    parcels_month: float  # parcelas por mês
    salary_month: float | None  # salário líquido típico
    share: float | None  # (fixas + parcelas) / salário, em %
    items: list[FixedOut]
    parcels: list[ParcelOut]
    candidates: list[CandidateOut]
    names: list[str]
    months: list[str]
    by_category: list[GroupOut]
    by_origin: list[GroupOut]
    insights: list[InsightOut]
    problems: list[str]


class HideIn(BaseModel):
    id: str
    hidden: bool


class GroupIn(BaseModel):
    payer_id: str
    name: str | None  # None/"" tira o pagador da despesa


class RenameIn(BaseModel):
    old: str
    new: str


class SavedOut(BaseModel):
    message: str


def _f(v: Decimal) -> float:
    return float(round(v, 2))


def _brl(v: Decimal) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _groups(items, key) -> list[GroupOut]:
    acc: dict[str, list] = defaultdict(list)
    for i in items:
        acc[key(i)].append(i)
    rows = [GroupOut(label=k, value=_f(sum((i.monthly for i in v), D(0))), count=len(v)) for k, v in acc.items()]
    return sorted(rows, key=lambda g: -g.value)


def present(r: FixedReport) -> SummaryOut:
    active = [i for i in r.items if not i.hidden]
    fixed = sum((i.monthly for i in active), D(0))
    parcels_month = sum((p.amount for p in r.parcels), D(0))
    share = (fixed + parcels_month) / r.salary_month if r.salary_month else None

    insights: list[InsightOut] = []
    if share is not None:
        pct = share * 100
        insights.append(
            InsightOut(
                tone="warn" if pct > 60 else ("info" if pct > 40 else "ok"),
                title=f"Fixas + parcelas levam {pct:.0f}% do salário",
                detail=f"{_brl(fixed + parcels_month)} por mês contra um salário típico de {_brl(r.salary_month)}. "
                "Uma referência comum é deixar as despesas fixas abaixo de 50% da renda.",
            )
        )
    housing = [i for i in active if i.category == "Moradia"]
    if housing:
        total = sum((i.monthly for i in housing), D(0))
        detail = " + ".join(f"{i.name} {_brl(i.monthly)}" for i in housing)
        if r.salary_month:
            detail += f" = {total / r.salary_month * 100:.0f}% do salário (referência: até 30%)."
        insights.append(InsightOut(tone="info", title=f"Moradia: {_brl(total)}/mês", detail=detail))
    subs = [i for i in active if i.category == "Assinaturas"]
    if subs:
        total = sum((i.monthly for i in subs), D(0))
        insights.append(
            InsightOut(
                tone="info",
                title=f"Assinaturas: {_brl(total)}/mês ({_brl(total * 12)}/ano)",
                detail=", ".join(i.name for i in subs) + ". Vale revisar se ainda usa todas.",
            )
        )
    if r.parcels:
        soon = [p for p in r.parcels if p.remaining <= 3]
        if soon:
            freed = sum((p.amount for p in soon), D(0))
            insights.append(
                InsightOut(
                    tone="ok",
                    title=f"Em até 3 meses, {_brl(freed)}/mês de parcelas acabam",
                    detail=", ".join(f"{p.name} ({p.ends[5:]}/{p.ends[:4]})" for p in soon[:4]) + ".",
                )
            )
    return SummaryOut(
        today=r.today,
        fixed_month=_f(fixed),
        parcels_month=_f(parcels_month),
        salary_month=_f(r.salary_month) if r.salary_month else None,
        share=float(round(share * 100, 1)) if share is not None else None,
        items=[
            FixedOut(
                id=i.id,
                name=i.name,
                category=i.category,
                origins=list(i.origins),
                hows=list(i.hows),
                payers=[PayerOut(id=a, name=b, origin=c) for a, b, c in i.payers],
                monthly=_f(i.monthly),
                months=i.months,
                window=i.window,
                last_day=i.last_day,
                source=i.source,
                hidden=i.hidden,
                history=[_f(v) for v in i.history],
                low=_f(min(v for v in i.history if v > 0)) if any(v > 0 for v in i.history) else None,
                high=_f(max(i.history)) if any(v > 0 for v in i.history) else None,
            )
            for i in r.items
        ],
        parcels=[
            ParcelOut(**{**p.__dict__, "amount": _f(p.amount), "remaining_total": _f(p.remaining_total)})
            for p in r.parcels
        ],
        candidates=[CandidateOut(**{**c.__dict__, "total": _f(c.total)}) for c in r.candidates],
        names=r.names,
        months=r.months,
        by_category=_groups(active, lambda i: i.category),
        by_origin=_groups(active, lambda i: " / ".join(i.origins)),
        insights=insights,
        problems=r.problems,
    )


def _store(ctx: AppContext) -> FixedStore:
    return FixedStore(ctx.settings.sources.processed / "fixas.json")


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    return present(build(ctx, dt.date.today()))


@router.post("/ocultar", response_model=SavedOut)
def hide(body: HideIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    _store(ctx).hide(body.id, body.hidden)
    return SavedOut(message="Não conta mais como fixa." if body.hidden else "Voltou para as despesas fixas.")


@router.post("/grupo", response_model=SavedOut)
def group(body: GroupIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    name = " ".join((body.name or "").split())
    _store(ctx).group(body.payer_id, name or None)
    return SavedOut(message=f'Agora faz parte de "{name}".' if name else "Saiu da despesa.")


@router.post("/renomear", response_model=SavedOut)
def rename(body: RenameIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    new = " ".join(body.new.split())
    if not new:
        raise InvalidFileError("Dê um nome para a despesa.")
    report = build(ctx, dt.date.today())
    item = next((i for i in report.items if i.name == body.old), None)
    if item is None:
        raise InvalidFileError("Despesa não encontrada. Atualize a página.")
    _store(ctx).rename(body.old, new, [pid for pid, _, _ in item.payers])
    return SavedOut(message=f'Renomeada para "{new}".')
