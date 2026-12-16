"""Formato da API do Painel. Dinheiro em reais."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel


class PartOut(BaseModel):
    label: str
    done: float
    coming: float


class ReadingOut(BaseModel):
    tone: str
    title: str
    detail: str
    screen: str


class PanelOut(BaseModel):
    today: dt.date
    month: str
    months: list[str]
    future: bool
    current: bool
    goal_save: float | None
    goal_cap: float | None
    came_in: float
    went_out: float
    coming_in: float
    coming_out: float
    saved: float
    expected: float
    in_parts: list[PartOut]
    out_parts: list[PartOut]
    card_personal: float
    account_out: float
    cap_used: float
    card_open: bool
    readings: list[ReadingOut]
    problems: list[str]


class GoalIn(BaseModel):
    tipo: str  # "sobra" | "teto"
    valor: float | None  # None apaga


class SavedOut(BaseModel):
    message: str
