from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from ...api.deps import get_context
from ...context import AppContext
from ..banco_horas.api import bank_hours_service as build_bank_service
from .domain import BankPayment
from .presenter import present_salary
from .schemas import SalaryOut
from .service import SalarioService

router = APIRouter(prefix="/api/salario", tags=["salario"])


def get_service(ctx: AppContext = Depends(get_context)) -> SalarioService:
    def bank_payments() -> list[BankPayment]:
        # O painel de salário é uma previsão: pede ao banco de horas a versão com projeção.
        report = build_bank_service(ctx, projection=True).report()
        return [BankPayment(p.pay_date, p.gross, f"banco {p.competence}") for p in report.payments]

    return SalarioService(
        payslips=ctx.payslips,
        calendar=ctx.calendar,
        bank_payments=bank_payments,
        today=date.today(),
        december_payday=ctx.settings.payroll.december_payday,
    )


@router.get("/resumo", response_model=SalaryOut)
def summary(
    ano: int | None = None, ctx: AppContext = Depends(get_context), service: SalarioService = Depends(get_service)
) -> SalaryOut:
    return present_salary(service.report(ano), service.years(), ctx.settings.payroll.hours_divisor)


# ---- salário pelo extrato -------------------------------------------------------------------

from decimal import Decimal  # noqa: E402

from pydantic import BaseModel  # noqa: E402

from .extrato import KIND_LABEL, annual  # noqa: E402
from .extrato import build as build_statement


class PartOut(BaseModel):
    label: str
    value: float


class DepositOut(BaseModel):
    day: date
    amount: float
    matched: bool
    kind: str | None
    competence: str | None
    gross: float | None
    earnings: list[PartOut]
    deductions: list[PartOut]


class StatementOut(BaseModel):
    year: int
    total: float  # o que caiu na conta como salário
    matched: int
    deposits: list[DepositOut]
    earnings: list[PartOut]  # o ano em partes, sem contar duas vezes
    deductions: list[PartOut]
    missing: list[str]  # holerites sem depósito na conta
    statement_until: date | None


def _parts(values: dict) -> list[PartOut]:
    return [PartOut(label=k, value=float(round(v, 2))) for k, v in sorted(values.items(), key=lambda kv: -kv[1]) if v]


@router.get("/extrato", response_model=StatementOut)
def statement(ano: int | None = None, ctx: AppContext = Depends(get_context)) -> StatementOut:
    year = ano or date.today().year
    s = build_statement(ctx, year)
    earnings, deductions = annual(s)
    return StatementOut(
        year=year,
        total=float(round(sum((d.amount for d in s.deposits), Decimal(0)), 2)),
        matched=sum(1 for d in s.deposits if d.matched),
        deposits=[
            DepositOut(
                day=d.day,
                amount=float(d.amount),
                matched=d.matched,
                kind=KIND_LABEL.get(d.payslip.kind.value) if d.payslip else None,
                competence=d.payslip.competence if d.payslip else None,
                gross=float(sum(d.earnings.values(), Decimal(0))) if d.payslip else None,
                earnings=_parts(d.earnings),
                deductions=_parts(d.deductions),
            )
            for d in reversed(s.deposits)
        ],
        earnings=_parts(earnings),
        deductions=_parts(deductions),
        missing=[
            f"{KIND_LABEL.get(p.kind.value, p.kind.value)} {p.competence} (pago em {p.paid_on:%d/%m}, R$ {p.net})"
            for p in s.missing
        ],
        statement_until=s.statement_until,
    )
