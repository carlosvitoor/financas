"""Formato da API de Rescisão."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class LineOut(BaseModel):
    label: str
    earning: float
    deduction: float
    taxed: bool  # False: indenizado, sem INSS nem IR


class OptionOut(BaseModel):
    id: str
    title: str
    lines: list[LineOut]
    gross: float  # bruto da rescisão
    deductions: float
    net: float  # líquido: o que cai na conta
    notice_days: int
    contract_end: date
    fgts_deposit: float
    fgts_total: float
    fgts_fine: float
    fgts_withdraw: float
    net_if_waived: float | None


class RescisaoOut(BaseModel):
    today: date
    admission: date
    service_years: int
    service_months: int
    pay_until: date
    salary: float
    thirteenth_averages: float
    vacation_averages: float
    vacation_period_start: date
    fgts_balance: float
    fgts_pending: float
    bank_hours: float
    options: list[OptionOut]
    warnings: list[str]
