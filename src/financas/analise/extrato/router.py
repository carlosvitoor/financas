from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.extrato.salario import KIND_LABEL, annual
from financas.analise.extrato.salario import build as build_statement
from financas.analise.extrato.service import CHECKED, LINKS, UNEXPLAINED, Report, build
from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.categorias import ENTRADA, SAIDA

router = APIRouter(prefix="/api/extrato", tags=["extrato"])
D = Decimal


class RowOut(BaseModel):
    label: str
    direction: str
    total: float
    count: int
    share: float  # % do que entrou (ou saiu) no período
    href: str
    check: str  # "bate" | "perto" | "" (sem fonte para conferir)
    check_detail: str
    details: list[tuple[str, float]]


class MonthOut(BaseModel):
    month: str
    entrou: float
    saiu: float
    unexplained: float
    explained_share: float | None


class PendingOut(BaseModel):
    source: str = "conta"
    key: str
    direction: str
    name: str
    category: str
    total: float
    count: int
    last_day: dt.date


class SummaryOut(BaseModel):
    year: int
    month: str | None
    months_available: list[str]
    opening: float | None
    opening_day: dt.date | None
    closing: float | None
    closing_day: dt.date | None
    entrou: float
    saiu: float
    balance_ok: bool | None  # inicial + entrou - saiu = final
    explained_share: float | None
    unexplained: float
    entradas: list[RowOut]
    saidas: list[RowOut]
    months: list[MonthOut]
    pending: list[PendingOut]
    saida_groups: list[dict]
    entrada_groups: list[dict]
    problems: list[str]


def _f(v: Decimal) -> float:
    return float(round(v, 2))


def _brl(v: Decimal) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _checks(ctx, year: int) -> dict[str, tuple[str, str]]:
    """Conferências de Entradas x Saídas (extrato x holerites/faturas) no ano, por assunto."""
    from financas.analise.fluxo.api import FluxoService, collect

    today = dt.date.today()
    report = FluxoService(lambda y: collect(ctx, y, today), today).report(year)
    out: dict[str, tuple[str, str]] = {}
    cards_diff, cards = D(0), []
    for c in report.checks:
        diff = c.by_statement - c.by_source
        if c.source.id.startswith("cartao-"):
            cards_diff += diff
            cards.append(f"{c.source.label}: extrato {_brl(c.by_statement)} x faturas {_brl(c.by_source)}")
            continue
        label = CHECKED.get(c.source.id)
        if label:
            ok = abs(diff) < D("0.01")
            out[label] = (
                "bate" if ok else "perto",
                f"{'Bate' if ok else 'Diferença de ' + _brl(abs(diff))} com {('os holerites' if label == 'Salário' else 'a planilha')} no ano.",
            )
    if cards:
        ok = abs(cards_diff) < D("0.01")
        out["Cartões (faturas pagas)"] = (
            "bate" if ok else "perto",
            "; ".join(cards) + ". Pagamento antecipado ou da fatura de dez/2025 cai em outro mês.",
        )
    return out


def present(r: Report, checks: dict[str, tuple[str, str]], tax) -> SummaryOut:
    entrou = sum((x.total for x in r.rows if x.direction == ENTRADA), D(0))
    saiu = sum((x.total for x in r.rows if x.direction == SAIDA), D(0))
    unexp = sum((x.total for x in r.rows if x.label == UNEXPLAINED), D(0))
    moved = entrou + saiu

    def rows(direction: str, total: Decimal) -> list[RowOut]:
        out = []
        for x in r.rows:
            if x.direction != direction:
                continue
            check, detail = checks.get(x.label, ("", "")) if r.month is None else ("", "")
            out.append(
                RowOut(
                    label=x.label,
                    direction=direction,
                    total=_f(x.total),
                    count=x.count,
                    share=_f(x.total / total * 100) if total else 0.0,
                    href=LINKS.get(x.label, "#/categorias/lista"),
                    check=check,
                    check_detail=detail,
                    details=[(k, _f(v)) for k, v in sorted(x.categories.items(), key=lambda kv: -kv[1])[:6]],
                )
            )
        return out

    balance_ok = None
    if r.opening is not None and r.closing is not None:
        balance_ok = abs(r.opening + entrou - saiu - r.closing) < D("0.01")
    return SummaryOut(
        year=r.year,
        month=r.month,
        months_available=r.months_available,
        opening=_f(r.opening) if r.opening is not None else None,
        opening_day=r.opening_day,
        closing=_f(r.closing) if r.closing is not None else None,
        closing_day=r.closing_day,
        entrou=_f(entrou),
        saiu=_f(saiu),
        balance_ok=balance_ok,
        explained_share=_f((moved - unexp) / moved * 100) if moved else None,
        unexplained=_f(unexp),
        entradas=rows(ENTRADA, entrou),
        saidas=rows(SAIDA, saiu),
        months=[
            MonthOut(
                month=m,
                entrou=_f(a),
                saiu=_f(b),
                unexplained=_f(u),
                explained_share=_f((a + b - u) / (a + b) * 100) if a + b else None,
            )
            for m, a, b, u in r.months
        ],
        pending=[
            PendingOut(key=k, direction=d, name=n, category=c, total=_f(t), count=q, last_day=day)
            for k, d, n, c, t, q, day in r.pending
        ],
        saida_groups=[{"group": g, "categories": n} for g, n in tax.options(SAIDA)],
        entrada_groups=[{"group": g, "categories": n} for g, n in tax.options(ENTRADA)],
        problems=r.problems,
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ano: int | None = None, mes: str | None = None, ctx: AppContext = Depends(get_context)) -> SummaryOut:
    year = ano or dt.date.today().year
    return present(build(ctx, year, mes), _checks(ctx, year), ctx.taxonomy())


# ---- salário pelo extrato: cada depósito de salário ligado ao holerite que o explica -------------------------------------------------------------------


class PartOut(BaseModel):
    label: str
    value: float


class DepositOut(BaseModel):
    day: dt.date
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
    statement_until: dt.date | None


def _parts(values: dict) -> list[PartOut]:
    return [PartOut(label=k, value=float(round(v, 2))) for k, v in sorted(values.items(), key=lambda kv: -kv[1]) if v]


@router.get("/salario", response_model=StatementOut)
def salary_statement(ano: int | None = None, ctx: AppContext = Depends(get_context)) -> StatementOut:
    year = ano or dt.date.today().year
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
