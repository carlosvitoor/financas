"""Caso de uso: junta a conta, as despesas fixas e a Revenda e monta o mês da Conta corrente."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.analise.conta.domain import MonthReport, Sources, buckets, move_id, resale_ids
from financas.analise.conta.domain import build as build_month
from financas.analise.conta.store import Store
from financas.core.errors import AppError
from financas.core.months import START, span
from financas.gastos.api import ENTRADA, SAIDA, fixed_expenses, load_account
from financas.revenda.api import resale_payments

MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]  # fmt: skip
ACCOUNT = "conta:"  # pagador das despesas fixas que é a conta corrente


def month_name(key: str) -> str:
    return MONTHS[int(key[5:7]) - 1]


@dataclass
class View:
    today: date
    report: MonthReport | None
    statement_until: date | None
    options_out: list[tuple[str, list[str]]] = field(default_factory=list)
    options_in: list[tuple[str, list[str]]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _store(ctx) -> Store:
    return Store(ctx.data_file("conta_corrente"))


def build(ctx, today: date, month: str | None = None) -> View:
    loaded, account = load_account(ctx)
    tax = ctx.taxonomy()
    view = View(today, None, None, tax.options(SAIDA), tax.options(ENTRADA), list(loaded.problems))
    if account is None:
        return view
    view.statement_until = max(s.end for s in loaded.statements)
    last = max(f"{view.statement_until:%Y-%m}", START)
    months = span(START, min(last, f"{today:%Y-%m}") if f"{today:%Y-%m}" >= START else START)
    wanted = month if month in months else months[-1]

    sources = _sources(ctx, today, view.problems, view.statement_until)

    view.report = build_month(
        account.moves,
        months,
        wanted,
        sources,
        month_name,
    )
    return view


def _sources(ctx, today: date, problems: list[str], statement_until: date | None) -> Sources:
    """O que vem de fora da conta: despesas fixas pagas por ela, vendas e pedidos da Revenda, suas marcações."""
    fixed_keys: set[str] = set()
    try:
        for item in fixed_expenses(ctx, today).items:
            if not item.hidden:
                fixed_keys |= {pid.removeprefix(ACCOUNT) for pid, _, _ in item.payers if pid.startswith(ACCOUNT)}
    except AppError as error:
        problems.append(f"Despesas fixas não separadas: {error.message}")
    try:
        payments = resale_payments(ctx)
    except AppError as error:
        payments = []
        problems.append(f"Revenda não separada: {error.message}")
    return Sources(fixed_keys, payments, _store(ctx).resale(), statement_until)


def account_buckets(ctx, today: date) -> dict[tuple[date, str, Decimal, str], str]:
    """(dia, direção, valor, nome) de cada lançamento da conta -> onde ele aparece (tela, "Conta corrente" ou
    "" quando não é gasto nem renda). Para outras telas dividirem o que passou pela conta."""
    loaded, account = load_account(ctx)
    if account is None:
        return {}
    until = max(s.end for s in loaded.statements)
    sources = _sources(ctx, today, [], until)
    where = buckets(account.moves, sources.fixed_keys, resale_ids(account.moves, sources.payments, sources.marked))
    return {(m.entry.day, m.direction, m.value, m.name): where[move_id(m)] for m in account.moves}


def mark_resale(ctx, move_id: str, on: bool) -> None:
    _store(ctx).set_resale(move_id, on)
