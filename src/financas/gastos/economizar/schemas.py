"""Formato da API de Onde economizar."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class MonthSpendOut(BaseModel):
    competence: str
    total: float
    count: int  # compras no mês
    first: date  # primeiro dia lido no mês
    last: date  # último dia lido no mês
    partial: bool  # o mês não foi lido inteiro


class PlaceOut(BaseModel):
    name: str
    months: list[MonthSpendOut]
    total: float  # no período lido
    count: int
    pace: float  # por mês (total ÷ dias × 30)
    ticket: float | None  # valor médio de cada compra


class EconomizarOut(BaseModel):
    configured: bool  # False: nada em config/settings.json → economizar
    since: date | None
    until: date | None  # último dia lido em todas as fontes
    places: list[PlaceOut]
    total_pace: float
