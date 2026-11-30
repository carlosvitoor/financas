"""Formato da API do FGTS."""
from __future__ import annotations

import datetime as dt
from datetime import date

from pydantic import BaseModel


class DepositOut(BaseModel):
    competence: str
    due: date
    amount: float
    parts: dict[str, float]
    projected: bool


class InformedOut(BaseModel):
    date: dt.date  # campo chamado "date": a anotação usa o módulo para não se sombrear
    balance: float
    deposited: float   # depósitos que já deviam estar na conta nessa data
    gain: float        # saldo - depósitos (rendimento acumulado)


class FgtsOut(BaseModel):
    today: date
    year: int
    anchor: InformedOut | None
    estimate_today: float
    estimate_year_end: float
    pending_after_year: float
    deposited_total: float        # depósitos dos holerites (sem previsão)
    deposited_in_year: float
    regular_deposit: float | None
    monthly_rate_pct: float | None
    annual_rate_pct: float | None
    fine_estimate: float          # 40% sobre o saldo estimado de hoje
    deposits: list[DepositOut]
    informed: list[InformedOut]
    warnings: list[str]


class InformIn(BaseModel):
    balance: str
    date: dt.date | None = None
