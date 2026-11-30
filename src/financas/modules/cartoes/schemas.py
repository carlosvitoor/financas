"""Formato da API de cartões. Dinheiro em reais."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class CardOut(BaseModel):
    id: str
    bank: str
    last4: str | None
    limit_total: float | None
    limit_available: float | None
    invoices: int


class InvoiceOut(BaseModel):
    competence: str
    due: date
    closing: date | None
    spent: float           # gasto da fatura (soma dos lançamentos)
    to_pay: float          # total do boleto
    count: int
    by_category: dict[str, float]


class InsightOut(BaseModel):
    tone: str
    title: str
    detail: str


class CategoryRowOut(BaseModel):
    category: str
    value: float
    average: float | None
    delta: float | None


class MerchantRowOut(BaseModel):
    merchant: str
    name: str
    category: str
    source: str            # "você" | "banco" | "—"
    count: int
    total: float
    last_day: date


class TransactionOut(BaseModel):
    day: date
    description: str
    name: str
    merchant: str
    amount: float
    category: str
    source: str
    installment: str | None
    international: bool
    kind: str


class SubscriptionOut(BaseModel):
    merchant: str
    name: str
    monthly: float
    months: int
    last_day: date
    category: str


class InstallmentOut(BaseModel):
    name: str
    day: date
    current: int
    total: int
    amount: float
    remaining: int
    remaining_total: float
    ends: str              # competência da última parcela


class CommitmentOut(BaseModel):
    competence: str
    installments: float
    subscriptions: float


class CategoryGroupOut(BaseModel):
    group: str
    categories: list[str]


class SummaryOut(BaseModel):
    today: date
    cards: list[CardOut]
    card: str | None
    invoice: InvoiceOut | None
    previous_average: float | None
    insights: list[InsightOut]
    categories: list[CategoryRowOut]
    top_merchants: list[MerchantRowOut]
    transactions: list[TransactionOut]
    history: list[InvoiceOut]
    subscriptions: list[SubscriptionOut]
    installments: list[InstallmentOut]
    commitments: list[CommitmentOut]
    uncategorized: list[MerchantRowOut]
    merchants: list[MerchantRowOut]
    category_options: list[str]
    category_groups: list[CategoryGroupOut] = []   # as mesmas opções, por grupo
    problems: list[str]


class CategoryIn(BaseModel):
    merchant: str
    category: str | None   # None/"" remove a regra (volta para a categoria do banco)


class SavedOut(BaseModel):
    message: str
