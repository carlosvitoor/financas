"""Formato da API de Gastos do mês."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class CategoryOut(BaseModel):
    name: str
    total: float
    count: int


class GroupOut(BaseModel):
    name: str
    total: float
    count: int
    previous: float | None  # no mês anterior, se ele foi lido inteiro
    categories: list[CategoryOut]


class MonthOut(BaseModel):
    competence: str
    total: float
    previous: float | None
    read_until: date
    complete: bool
    groups: list[GroupOut]


class GastosOut(BaseModel):
    months: list[MonthOut]  # do mais antigo ao mais novo
