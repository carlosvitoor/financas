"""Formato da API: o que a tela recebe e envia."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel

from financas.gastos.beneficios.api import BenefitFixedOut

D = Decimal


class PayerOut(BaseModel):
    id: str
    name: str
    origin: str


class FixedOut(BaseModel):
    id: str
    name: str
    category: str
    origins: list[str]
    hows: list[str]
    payers: list[PayerOut]
    monthly: float
    months: int
    window: int
    last_day: dt.date
    source: str
    hidden: bool
    history: list[float]  # um valor por mês de SummaryOut.months
    low: float | None  # menor e maior valor pago nos meses com cobrança
    high: float | None


class ParcelOut(BaseModel):
    name: str
    origin: str
    current: int
    total: int
    amount: float
    remaining: int
    remaining_total: float
    ends: str


class CandidateOut(BaseModel):
    id: str
    name: str
    origin: str
    category: str
    total: float
    months: int
    last_day: dt.date


class GroupOut(BaseModel):
    label: str
    value: float
    count: int


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class SummaryOut(BaseModel):
    today: dt.date
    fixed_month: float  # despesas fixas por mês (sem parcelas)
    parcels_month: float  # parcelas por mês
    salary_month: float | None  # salário líquido típico
    share: float | None  # (fixas + parcelas) / salário, em %
    items: list[FixedOut]
    parcels: list[ParcelOut]
    candidates: list[CandidateOut]
    names: list[str]
    months: list[str]
    by_category: list[GroupOut]
    by_origin: list[GroupOut]
    insights: list[InsightOut]
    problems: list[str]
    benefit_items: list[BenefitFixedOut] = []  # pagas com o cartão de benefícios: fora dos totais
    benefit_month: float = 0


class HideIn(BaseModel):
    id: str
    hidden: bool


class GroupIn(BaseModel):
    payer_id: str
    name: str | None  # None/"" tira o pagador da despesa


class RenameIn(BaseModel):
    old: str
    new: str


class MonthlyIn(BaseModel):
    name: str  # nome da despesa
    value: float | None = None  # vazio = volta para a média do extrato


class SavedOut(BaseModel):
    message: str
