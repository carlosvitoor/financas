"""Formato da API do Plano de economia."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class TransferOut(BaseModel):
    day: date
    label: str
    amount: float
    estimate: bool  # ainda não é certo
    status: str  # "feito" (o dia já passou) | "hoje" | "proximo"


class SpendOut(BaseModel):
    label: str
    amount: float


class PlanMonthOut(BaseModel):
    competence: str
    salary: float  # líquido do mês
    fixed: float
    parcels: float
    daily: float  # dia a dia, do salário
    leftover: float  # sobra do salário (negativa: não cabe)
    goal: float  # guardar no mês: sobra do salário + extras
    transfers: list[TransferOut]
    saved: float | None  # foi para o cofrinho, pelo extrato (None: extrato do mês ainda não chegou)
    read_until: date | None
    benefit: list[SpendOut]  # saldo do cartão de benefícios por categoria (para gastar, não guardar)
    accumulated: float  # guardado pelo plano até o fim deste mês
    savings_end: float | None  # cofrinho previsto no fim do mês
    fgts_end: float | None  # FGTS previsto no fim do mês
    home_total: float | None  # cofrinho + FGTS: o que dá para usar no imóvel


class PlanoOut(BaseModel):
    today: date
    configured: bool  # False: falta plano.daily em config/settings.json
    daily: float
    total: float  # o plano inteiro
    until: str
    months: list[PlanMonthOut]
    problems: list[str]
