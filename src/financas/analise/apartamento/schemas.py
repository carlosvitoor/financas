"""Formato da API do Apartamento."""

from __future__ import annotations

from pydantic import BaseModel


class LoanOut(BaseModel):
    amount: float  # financiado
    payment: float  # parcela (sem seguros)
    first_interest: float  # juros dentro da primeira parcela
    first_principal: float  # parte da primeira parcela que vira sua
    total_interest: float  # juros no contrato inteiro, sem adiantar nada


class MonthOut(BaseModel):
    competence: str
    savings: float
    fgts: float
    total: float


class TargetOut(BaseModel):
    price: float
    rate_year: float  # ex.: 0.105
    term: int  # prazo em meses
    gross: float  # renda bruta usada
    max_payment: float  # parcela máxima aceita (sem seguros)
    insurance: float
    loan: LoanOut
    down: float  # entrada
    costs: float  # taxas em dinheiro
    needed: float  # entrada + taxas
    ready: str | None  # primeiro mês do plano em que dá para comprar
    months: list[MonthOut]
    per_10k: float  # quanto cada R$ 10 mil a mais de entrada tira da parcela


class ApartamentoOut(BaseModel):
    target: TargetOut | None
    housing_now: float
    rent_now: float
    condo_after: float
    saving_now: float  # quanto o plano guarda num mês comum
    savings_today: float | None  # cofrinho de hoje
    fgts_today: float | None  # FGTS de hoje
    problems: list[str]
