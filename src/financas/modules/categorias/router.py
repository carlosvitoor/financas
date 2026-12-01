from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.categorias import ENTRADA, SAIDA
from financas.core.errors import InvalidFileError
from financas.modules.categorias.service import Report, build, classify

router = APIRouter(prefix="/api/categorias", tags=["categorias"])
D = Decimal


class CategoryOut(BaseModel):
    name: str
    group: str
    direction: str
    custom: bool
    words: list[str]
    automatic: bool  # tem padrões do sistema (reconhece sozinha)
    total: float
    count: int
    examples: list[str]


class GroupOut(BaseModel):
    group: str
    direction: str
    total: float
    categories: list[CategoryOut]


class PendingOut(BaseModel):
    source: str
    key: str
    direction: str
    name: str
    origin: str
    category: str
    total: float
    count: int


class SummaryOut(BaseModel):
    year: int
    groups: list[GroupOut]
    pending: list[PendingOut]
    classified_share: float | None
    saida_groups: list[dict]
    entrada_groups: list[dict]
    problems: list[str]


class CategoryIn(BaseModel):
    name: str
    group: str
    direction: str = SAIDA
    words: list[str] | None = None


class WordsIn(BaseModel):
    name: str
    words: list[str]


class ClassifyIn(BaseModel):
    source: str  # "cartao" | "conta"
    key: str
    direction: str = SAIDA
    category: str | None


class SavedOut(BaseModel):
    message: str


def _f(v: Decimal) -> float:
    return float(round(v, 2))


def present(r: Report) -> SummaryOut:
    groups = []
    for direction in (SAIDA, ENTRADA):
        for group, names in r.tax.options(direction):
            cats = []
            for name in names:
                c = r.tax.categories[(direction, name)]
                u = r.usage.get((direction, name))
                examples = sorted(u.names.items(), key=lambda kv: -kv[1])[:4] if u else []
                cats.append(
                    CategoryOut(
                        name=name,
                        group=group,
                        direction=direction,
                        custom=c.custom,
                        words=list(c.words),
                        automatic=bool(c.patterns),
                        total=_f(u.total) if u else 0.0,
                        count=u.count if u else 0,
                        examples=[n for n, _ in examples],
                    )
                )
            groups.append(
                GroupOut(
                    group=group,
                    direction=direction,
                    total=_f(sum((D(str(c.total)) for c in cats), D(0))),
                    categories=cats,
                )
            )
    return SummaryOut(
        year=r.year,
        groups=groups,
        pending=[
            PendingOut(
                source=p.source,
                key=p.key,
                direction=p.direction,
                name=p.name,
                origin=p.origin,
                category=p.category,
                total=_f(p.total),
                count=p.count,
            )
            for p in r.pending
        ],
        classified_share=_f(r.classified_share * 100) if r.classified_share is not None else None,
        saida_groups=[{"group": g, "categories": n} for g, n in r.tax.options(SAIDA)],
        entrada_groups=[{"group": g, "categories": n} for g, n in r.tax.options(ENTRADA)],
        problems=r.problems,
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ano: int | None = None, ctx: AppContext = Depends(get_context)) -> SummaryOut:
    return present(build(ctx, ano or dt.date.today().year))


@router.post("/categoria", response_model=SavedOut)
def save_category(body: CategoryIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    name, group = " ".join(body.name.split()), " ".join(body.group.split())
    if not name or not group:
        raise InvalidFileError("Informe o nome e o grupo da categoria.")
    if body.direction not in (SAIDA, ENTRADA):
        raise InvalidFileError("Direção inválida.")
    ctx.taxonomy().save_category(name, group, body.direction, body.words)
    return SavedOut(message=f'Categoria "{name}" salva em {group}.')


@router.post("/palavras", response_model=SavedOut)
def save_words(body: WordsIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    ctx.taxonomy().set_words(body.name, body.words)
    return SavedOut(message=f'Palavras de "{body.name}" salvas. Valem para cartões e conta.')


@router.post("/classificar", response_model=SavedOut)
def classify_one(body: ClassifyIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    if body.source not in ("cartao", "conta"):
        raise InvalidFileError("Origem inválida.")
    classify(ctx, body.source, body.key, body.direction, body.category or None)
    return SavedOut(
        message=f'Agora em "{body.category}".' if body.category else "Voltou para a classificação automática."
    )
