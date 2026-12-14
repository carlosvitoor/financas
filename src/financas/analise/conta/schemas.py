"""Formato da API da Conta corrente. Dinheiro em reais."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel


class LineOut(BaseModel):
    id: str
    day: dt.date
    name: str
    key: str
    direction: str
    amount: float
    category: str
    subject: str
    how: str  # "Pix", "Pix (QR code)", "Débito automático", "Boleto"...
    business: bool  # assunto Negócios: pode ser da Revenda
    marked: bool  # você marcou como da Revenda


class SubjectOut(BaseModel):
    name: str
    direction: str
    value: float
    previous: float | None
    count: int
    lines: list[LineOut]


class PersonOut(BaseModel):
    name: str
    key: str
    sent: float
    received: float
    count: int
    lines: list[LineOut]


class ChangeOut(BaseModel):
    tone: str
    title: str
    detail: str
    subject: str
    direction: str


class TotalsOut(BaseModel):
    went_out: float
    came_in: float
    pix_out: float
    debits: float


class ElsewhereOut(BaseModel):
    screen: str
    value: float


class CategoryGroupOut(BaseModel):
    group: str
    categories: list[str]


class ContaOut(BaseModel):
    today: dt.date
    month: str | None
    months: list[str]
    previous_month: str | None
    statement_until: dt.date | None
    until: dt.date | None
    totals: TotalsOut | None
    before: TotalsOut | None
    out_subjects: list[SubjectOut]
    in_subjects: list[SubjectOut]
    people: list[PersonOut]
    changes: list[ChangeOut]
    uncategorized: list[LineOut]
    marked: list[LineOut]
    elsewhere_out: list[ElsewhereOut]
    elsewhere_in: list[ElsewhereOut]
    out_options: list[CategoryGroupOut]
    in_options: list[CategoryGroupOut]
    problems: list[str]


class RuleIn(BaseModel):
    key: str
    direction: str
    category: str | None  # None/"" volta para a classificação automática


class ResaleIn(BaseModel):
    id: str
    revenda: bool


class SavedOut(BaseModel):
    message: str
