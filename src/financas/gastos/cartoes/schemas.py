"""Formato da API de cartões. Dinheiro em reais."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class CardOut(BaseModel):
    id: str
    bank: str
    last4: str | None


class CardMonthOut(BaseModel):
    card: str
    bank: str
    closed: bool  # a fatura do mês já fechou (há PDF)
    due: date | None
    to_pay: float  # fechada: o boleto; aberta: o que já está preso nela (parcelas + assinaturas)
    personal: float
    business: float


class CategoryLineOut(BaseModel):
    category: str
    group: str
    value: float
    budget: float | None  # teto desta categoria, se houver
    count: int


class CutOut(BaseModel):
    tone: str  # warn | info | ok
    title: str
    detail: str
    category: str | None  # clicar abre os lançamentos desta categoria


class EndingOut(BaseModel):
    name: str
    amount: float


class CommitmentOut(BaseModel):
    competence: str
    installments: float
    subscriptions: float
    personal: float  # parte pessoal (o que come o teto)
    ending: list[EndingOut]  # compras cuja última parcela é neste mês


class SubscriptionOut(BaseModel):
    merchant: str
    name: str
    monthly: float
    category: str


class TransactionOut(BaseModel):
    day: date
    card: str
    name: str
    merchant: str
    amount: float
    category: str
    group: str
    source: str  # "você" | "banco" | "automática" | "—"
    installment: str | None
    business: bool


class MerchantRowOut(BaseModel):
    merchant: str
    name: str
    count: int
    total: float


class CategoryGroupOut(BaseModel):
    group: str
    categories: list[str]


class SummaryOut(BaseModel):
    today: date
    month: str  # "AAAA-MM", mês da fatura (vencimento)
    months: list[str]  # meses que dá para ver: os com fatura e os próximos (só o que já está preso)
    card: str | None  # filtro de cartão (None = todos)
    all_cards: list[CardOut]
    cards: list[CardMonthOut]  # os cartões do mês, cada um fechado ou ainda aberto
    open: bool  # algum cartão do mês ainda não fechou
    personal: float  # gasto pessoal nas faturas fechadas do mês
    business: float  # negócio (estoque, fornecedores) nas faturas fechadas
    to_pay: float
    committed_personal: float  # nas faturas abertas: parte pessoal já presa
    budget_total: float | None  # teto do pessoal no mês
    room: float | None  # quanto do teto ainda cabe
    categories: list[CategoryLineOut]  # pessoal
    business_lines: list[CategoryLineOut]
    cuts: list[CutOut]
    commitments: list[CommitmentOut]
    subscriptions: list[SubscriptionOut]
    transactions: list[TransactionOut]  # das faturas fechadas do mês
    uncategorized: list[MerchantRowOut]  # estabelecimentos sem categoria (todas as faturas)
    category_groups: list[CategoryGroupOut]
    problems: list[str]


class CategoryIn(BaseModel):
    merchant: str
    category: str | None  # None/"" remove a regra (volta para a categoria do banco)


class BudgetIn(BaseModel):
    categoria: str | None = None  # None = teto total do pessoal
    valor: str | None = None  # vazio tira o teto


class SavedOut(BaseModel):
    message: str
