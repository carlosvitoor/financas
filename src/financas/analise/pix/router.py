from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.pix import service
from financas.analise.pix.service import ROLES, PersonLine, RoleStore
from financas.api.deps import get_context
from financas.context import AppContext
from financas.gastos.api import ENTRADA, SAIDA

router = APIRouter(prefix="/api/pix", tags=["pix"])


class RoleOut(BaseModel):
    value: str
    label: str


class AmountOut(BaseModel):
    value: float
    count: int
    role: str | None
    suggestion: str | None


class PersonOut(BaseModel):
    key: str
    name: str
    direction: str
    count: int
    total: float
    last_day: dt.date
    category: str  # categoria de hoje na Conta corrente
    role: str | None
    suggestion: str | None
    pending: int
    amounts: list[AmountOut]


class SummaryOut(BaseModel):
    roles: dict[str, list[RoleOut]]  # direção -> papéis possíveis, na ordem
    people: list[PersonOut]
    totals: dict[str, dict[str, float]]  # direção -> papel ("" = sem papel) -> total
    pix: int
    pending: int
    suggestions: int  # quantas regras "Aceitar sugestões" criaria
    problems: list[str]


class RoleIn(BaseModel):
    direcao: str
    chave: str
    valor: str | None = None  # vazio: a pessoa inteira; com valor: só os Pix desse valor
    papel: str | None = None  # None apaga a regra


class SavedOut(BaseModel):
    message: str


def _f(v: Decimal) -> float:
    return float(round(v, 2))


def _person(p: PersonLine) -> PersonOut:
    return PersonOut(
        key=p.key,
        name=p.name,
        direction=p.direction,
        count=p.count,
        total=_f(p.total),
        last_day=p.last_day,
        category=p.category,
        role=p.role,
        suggestion=p.suggestion,
        pending=p.pending,
        amounts=[AmountOut(value=_f(a.value), count=a.count, role=a.role, suggestion=a.suggestion) for a in p.amounts],
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    problems, _store, pix_map = service.build(ctx)
    return SummaryOut(
        roles={d: [RoleOut(value=r, label=ROLES[r]) for r in service.BY_DIRECTION[d]] for d in (ENTRADA, SAIDA)},
        people=[_person(p) for p in pix_map.people],
        totals={d: {r: _f(v) for r, v in t.items()} for d, t in pix_map.totals.items()},
        pix=pix_map.pix,
        pending=pix_map.pending,
        suggestions=len(service.accept_suggestions(pix_map)),
        problems=problems,
    )


@router.post("/papel", response_model=SavedOut)
def set_role(body: RoleIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    service.check_role(body.direcao, body.papel)
    key = service.rule_key(body.chave, body.valor)
    RoleStore(ctx.settings.sources.conta).save_many([(body.direcao, key, body.papel)])
    return SavedOut(message="Papel salvo." if body.papel else "Regra apagada.")


@router.post("/aceitar-sugestoes", response_model=SavedOut)
def accept(ctx: AppContext = Depends(get_context)) -> SavedOut:
    _problems, store, pix_map = service.build(ctx)
    changes = service.accept_suggestions(pix_map)
    store.save_many(changes)
    return SavedOut(message=f"{len(changes)} sugestão(ões) aceita(s).")
