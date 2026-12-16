from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.categorias import ENTRADA, SAIDA
from financas.core.errors import InvalidFileError
from financas.gastos.categorias.presenter import present
from financas.gastos.categorias.schemas import (
    CategoryIn,
    ClassifyIn,
    SavedOut,
    SummaryOut,
    WordsIn,
)
from financas.gastos.categorias.service import build, classify

router = APIRouter(prefix="/api/categorias", tags=["categorias"])
D = Decimal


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
