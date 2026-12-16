"""Formato da API do Financiamento."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class RunOut(BaseModel):
    payment: float
    months: int  # parcelas até quitar
    interest: float  # juros no contrato todo
    extra: float  # total amortizado por fora
    years: list[float]  # saldo devedor no fim de cada ano do contrato


class SimOut(BaseModel):
    amount: float  # financiado (o do contrato, ou o da meta do Apartamento)
    rate_year: float
    term: int
    yearly: float  # amortização por ano (13º)
    fgts_every: int  # meses entre usos do FGTS
    fgts_amount: float  # FGTS usado a cada vez
    base: RunOut  # sem amortizar
    plan: RunOut  # com a estratégia


class PaidOut(BaseModel):
    date: date
    amount: float


class TrackOut(BaseModel):
    date: date  # assinatura
    amount: float
    rate_year: float
    term: int
    elapsed: int  # parcelas já vencidas
    balance: float  # falta pagar hoje
    left_months: int  # parcelas que ainda faltam
    cut: int  # parcelas que sumiram com as amortizações
    saved: float  # juros poupados
    paid: list[PaidOut]


class FinanciamentoOut(BaseModel):
    sim: SimOut | None
    track: TrackOut | None
    problems: list[str]


class ContractIn(BaseModel):
    date: date
    amount: str
    rate_year: str  # em %, ex.: "10,5"
    months: int


class PaidIn(BaseModel):
    date: date
    amount: str
