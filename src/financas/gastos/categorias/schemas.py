"""Formato da API: o que a tela recebe e envia."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel

from financas.core.categorias import SAIDA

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
