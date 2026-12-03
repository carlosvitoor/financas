from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.pix import service
from financas.analise.pix.service import PIX, ROLES, PersonLine, PixLine, RoleStore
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
    role: str | None  # quem é (padrão para os Pix dela)
    suggestion: str | None
    amounts: list[AmountOut]


class NearOut(BaseModel):
    name: str
    value: float
    day: dt.date


class PixOut(BaseModel):
    id: str
    day: dt.date
    direction: str
    key: str
    name: str
    value: float
    category: str
    person_role: str | None
    role: str | None
    source: str  # "você" | "automático" | "conferir" | ""
    reason: str
    resale_amount: bool  # valor com cara de revenda (25/35 por unidade + frete)
    near: list[NearOut]  # Pix para fornecedor até 5 dias antes ou depois (entradas)


class SummaryOut(BaseModel):
    roles: dict[str, list[RoleOut]]  # direção -> papéis possíveis, na ordem
    people: list[PersonOut]
    pix: list[PixOut]  # do mais recente para o mais antigo
    totals: dict[str, dict[str, float]]  # direção -> papel ("" = sem papel) -> total
    pending: int  # Pix sem papel
    to_check: int  # Pix com papel calculado que pede sua conferência
    people_pending: int  # pessoas que você ainda não marcou
    suggestions: int  # quantas regras "Aceitar sugestões" criaria
    problems: list[str]


class RoleIn(BaseModel):
    direcao: str
    chave: str
    valor: str | None = None  # vazio: a pessoa inteira; com valor: só os Pix desse valor
    papel: str | None = None  # None apaga a regra


class PixRoleIn(BaseModel):
    id: str
    papel: str | None = None  # None volta para o papel calculado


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
        amounts=[AmountOut(value=_f(a.value), count=a.count, role=a.role, suggestion=a.suggestion) for a in p.amounts],
    )


def _pix(p: PixLine) -> PixOut:
    return PixOut(
        id=p.id,
        day=p.day,
        direction=p.direction,
        key=p.key,
        name=p.name,
        value=_f(p.value),
        category=p.category,
        person_role=p.person_role,
        role=p.role,
        source=p.source,
        reason=p.reason,
        resale_amount=p.resale_amount,
        near=[NearOut(name=n.name, value=_f(n.value), day=n.day) for n in p.near],
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    problems, _store, pix_map = service.build(ctx)
    return SummaryOut(
        roles={d: [RoleOut(value=r, label=ROLES[r]) for r in service.BY_DIRECTION[d]] for d in (ENTRADA, SAIDA)},
        people=[_person(p) for p in pix_map.people],
        pix=[_pix(p) for p in pix_map.pix],
        totals={d: {r: _f(v) for r, v in t.items()} for d, t in pix_map.totals.items()},
        pending=pix_map.pending,
        to_check=pix_map.to_check,
        people_pending=sum(1 for p in pix_map.people if not p.role),
        suggestions=len(service.accept_suggestions(pix_map)),
        problems=problems,
    )


@router.post("/papel", response_model=SavedOut)
def set_role(body: RoleIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """Quem é a pessoa (padrão para os Pix dela)."""
    service.check_role(body.direcao, body.papel)
    key = service.rule_key(body.chave, body.valor)
    RoleStore(ctx.settings.sources.conta).save_many([(body.direcao, key, body.papel)])
    return SavedOut(message="Papel salvo." if body.papel else "Regra apagada.")


@router.post("/lancamento", response_model=SavedOut)
def set_pix_role(body: PixRoleIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """Papel de um Pix só (vence o da pessoa)."""
    service.check_role(service.pix_direction(body.id), body.papel)
    RoleStore(ctx.settings.sources.conta).save_many([(PIX, body.id, body.papel)])
    return SavedOut(message="Pix marcado." if body.papel else "O Pix voltou para o papel calculado.")


@router.post("/aceitar-sugestoes", response_model=SavedOut)
def accept(ctx: AppContext = Depends(get_context)) -> SavedOut:
    _problems, store, pix_map = service.build(ctx)
    changes = service.accept_suggestions(pix_map)
    store.save_many(changes)
    return SavedOut(message=f"{len(changes)} sugestão(ões) aceita(s).")
