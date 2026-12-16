"""Modelos de fatura de cartão, independentes do banco."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Transaction:
    day: date
    description: str  # como veio na fatura
    amount: Decimal  # positivo = gasto; negativo = estorno/crédito
    merchant: str  # chave do estabelecimento (sem espaços, parcelas e números longos)
    bank_category: str | None  # categoria que o banco atribuiu (ou None)
    installment: tuple[int, int] | None = None  # (parcela atual, total)
    international: bool = False
    kind: str = "compra"  # "compra" | "iof" | "estorno"
    prepaid: bool = False  # parcela de compra já quitada antes (antecipada): não projeta as próximas


@dataclass
class Statement:
    card: str  # pasta do cartão (ex.: "itau")
    bank: str  # nome para exibir (ex.: "Itaú")
    file_name: str
    due: date  # vencimento
    closing: date | None  # fechamento (emissão)
    total: Decimal  # total desta fatura (impresso)
    card_last4: str | None
    limit_total: Decimal | None = None
    limit_available: Decimal | None = None
    next_installments: Decimal | None = None  # "Próxima fatura" do quadro de parceladas
    future_installments: Decimal | None = None  # "Total para próximas faturas"
    transactions: list[Transaction] = field(default_factory=list)
    future: list[Transaction] = field(default_factory=list)  # parcelas listadas para as próximas faturas
    problems: list[str] = field(default_factory=list)

    @property
    def spent(self) -> Decimal:
        return sum((t.amount for t in self.transactions), Decimal(0))

    @property
    def competence(self) -> str:
        return f"{self.due.year}-{self.due.month:02d}"
