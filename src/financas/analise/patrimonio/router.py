from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.patrimonio.cycles import Cycle, Event, Pay
from financas.analise.patrimonio.service import Report, build
from financas.analise.patrimonio.store import Store
from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import InvalidFileError

router = APIRouter(prefix="/api/patrimonio", tags=["patrimonio"])
D = Decimal


class FlowOut(BaseModel):
    day: dt.date
    label: str
    amount: float


class EventOut(BaseModel):
    day: dt.date
    label: str
    amount: float
    kind: str
    detail: str


class CycleOut(BaseModel):
    start: dt.date
    end: dt.date
    current: bool  # o período em que estamos (começa antes do próximo adiantamento)
    opening: float  # saldo da conta que já estava lá
    income: float  # adiantamento + folha
    bills: float  # faturas + contas fixas
    cards: float
    fixed: float
    from_previous: float
    to_next: float
    keep: float  # segurar do adiantamento para as contas depois da folha
    withdraw: float
    room: float  # teto para o dia a dia
    days: int
    extras_total: float
    savings_end: float
    salary: list[EventOut]
    extras: list[EventOut]
    bill_list: list[EventOut]
    withdrawals: list[EventOut]


class OpenBillOut(BaseModel):
    card: str
    bank: str
    due: dt.date
    closing: dt.date | None
    certain: float
    informed: float | None
    informed_day: dt.date | None


class OpenBillIn(BaseModel):
    card: str
    value: float | None = None  # vazio = apagar


class SummaryOut(BaseModel):
    today: dt.date
    account: float | None
    account_day: dt.date | None
    savings: float | None
    savings_informed: float | None
    savings_informed_day: dt.date | None
    savings_moves: list[FlowOut]
    fgts: float | None
    liquid: float | None
    total: float | None
    until: dt.date | None
    normal_salary: float
    open_bills: list[OpenBillOut]
    cycles: list[CycleOut]
    withdraw_total: float
    problems: list[str]


class SavingsIn(BaseModel):
    value: float
    day: dt.date | None = None


class SavedOut(BaseModel):
    message: str


def _f(v: Decimal | None) -> float | None:
    return float(round(v, 2)) if v is not None else None


def _events(events: list[Event]) -> list[EventOut]:
    return [EventOut(day=e.day, label=e.label, amount=_f(e.amount), kind=e.kind, detail=e.detail) for e in events]


def _cycle(c: Cycle, first: bool) -> CycleOut:
    cards = -sum((b.amount for b in c.bills if b.kind == "fatura"), D(0))
    return CycleOut(
        start=c.start,
        end=c.end,
        current=first and not (c.salary and c.salary[0].pay is Pay.ADVANCE),
        opening=_f(c.opening),
        income=_f(c.income),
        bills=_f(c.bills_total),
        cards=_f(cards),
        fixed=_f(c.bills_total - cards),
        from_previous=_f(c.from_previous),
        to_next=_f(c.to_next),
        keep=_f(c.keep),
        withdraw=_f(c.withdraw),
        room=_f(c.room),
        days=(c.end - c.start).days + 1,
        extras_total=_f(sum((e.amount for e in c.extras), D(0))),
        savings_end=_f(c.savings_end),
        salary=_events(c.salary),
        extras=_events(c.extras),
        bill_list=_events(c.bills),
        withdrawals=_events(c.withdrawals),
    )


def present(r: Report) -> SummaryOut:
    liquid = (r.account or D(0)) + (r.savings or D(0)) if r.account is not None or r.savings is not None else None
    return SummaryOut(
        today=r.today,
        account=_f(r.account),
        account_day=r.account_day,
        savings=_f(r.savings),
        savings_informed=_f(r.savings_informed.value),
        savings_informed_day=r.savings_informed.day,
        savings_moves=[FlowOut(day=f.day, label=f.label, amount=_f(f.amount)) for f in r.savings_moves],
        fgts=_f(r.fgts),
        liquid=_f(liquid),
        total=_f(liquid + (r.fgts or D(0))) if liquid is not None else None,
        until=r.until,
        normal_salary=_f(r.normal_salary),
        open_bills=[
            OpenBillOut(
                card=b.card,
                bank=b.bank,
                due=b.due,
                closing=b.closing,
                certain=_f(b.certain),
                informed=_f(b.informed.value),
                informed_day=b.informed.day,
            )
            for b in r.open_bills
        ],
        cycles=[_cycle(c, i == 0) for i, c in enumerate(r.cycles)],
        withdraw_total=_f(sum((c.withdraw for c in r.cycles), D(0))),
        problems=r.problems,
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    return present(build(ctx, dt.date.today()))


@router.post("/cofrinho", response_model=SavedOut)
def savings(body: SavingsIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    if body.value < 0:
        raise InvalidFileError("O saldo não pode ser negativo.")
    Store(ctx.settings.sources.processed / "patrimonio.json").save(D(str(body.value)), body.day or dt.date.today())
    # a reserva de emergência (Onde economizar) usa o mesmo saldo
    from financas.analise.economia.api import SettingsStore

    store = SettingsStore(ctx.settings.sources.processed / "economia.json")
    s = store.load()
    s.reserve_now = D(str(body.value))
    store.save(s)
    return SavedOut(message="Saldo do cofrinho salvo.")


@router.post("/fatura-aberta", response_model=SavedOut)
def open_bill(body: OpenBillIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    if body.value is not None and body.value < 0:
        raise InvalidFileError("O valor não pode ser negativo.")
    Store(ctx.settings.sources.processed / "patrimonio.json").save_open_bill(
        body.card, D(str(body.value)) if body.value is not None else None, dt.date.today()
    )
    return SavedOut(
        message="Valor da fatura aberta salvo." if body.value is not None else "Valor da fatura aberta apagado."
    )
