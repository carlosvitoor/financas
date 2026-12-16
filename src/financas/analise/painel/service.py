"""Caso de uso: junta o Mês a mês (sobra), Cartões e Conta corrente (teto e leituras) e as suas metas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from financas.analise.conta.api import account_buckets, account_month
from financas.analise.mes.api import HAPPENED, months
from financas.analise.mes.api import build as month_view
from financas.analise.painel.domain import SOON, AccountView, CardView, Inputs, Panel
from financas.analise.painel.domain import build as build_panel
from financas.analise.painel.store import KEYS, Store
from financas.core.errors import AppError, InvalidFileError
from financas.core.months import shift
from financas.gastos.api import card_month

MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]  # fmt: skip


def month_name(key: str) -> str:
    return MONTHS[int(key[5:7]) - 1]


def _store(ctx) -> Store:
    return Store(ctx.data_file("metas"))


def _card(ctx, month: str, problems: list[str]) -> CardView | None:
    try:
        m = card_month(ctx, month)
    except AppError as error:
        problems.append(f"Cartões fora do Painel: {error.message}")
        return None
    if m.month != month:
        return None
    top = next(((c.category, c.value) for c in m.categories if c.value > 0), None)
    by = {c.competence: c for c in m.commitments}
    return CardView(
        personal=m.personal + m.committed_personal,
        open=any(not c.closed for c in m.cards),
        top=top,
        endings=[
            (c.competence, [(e.name, e.amount) for e in c.ending])
            for c in m.commitments
            if month <= c.competence < shift(month, SOON) and c.ending
        ],
        subscriptions=[(m.names.get(s.merchant, s.name), s.monthly) for s in m.subscriptions],
        committed=(by[month].total, by[shift(month, -1)].total if shift(month, -1) in by else None)
        if month in by
        else None,
    )


def _account(ctx, today: date, month: str, problems: list[str]) -> AccountView | None:
    view = account_month(ctx, today, month)
    problems += view.problems
    r = view.report
    if r is None or r.month != month:
        return None
    change = r.changes[0] if r.changes else None
    return AccountView(r.totals.went_out, (change.tone, change.title, change.detail, change.value) if change else None)


def build(ctx, today: date, month: str | None = None) -> tuple[Panel, list[str]]:
    available = months(ctx, today)
    wanted = month if month in available else f"{today:%Y-%m}"
    view = month_view(ctx, today, date(int(wanted[:4]), int(wanted[5:]), 1))
    problems = list(view.warnings)
    inputs = Inputs(
        wanted,
        available,
        view.events,
        HAPPENED,
        account_buckets(ctx, today),
        _store(ctx).load(),
        today,
        _card(ctx, wanted, problems),
        _account(ctx, today, wanted, problems),
    )
    panel = build_panel(inputs, month_name)
    return panel, list(dict.fromkeys(problems))


def set_goal(ctx, key: str, value: Decimal | None) -> str:
    if key not in KEYS:
        raise InvalidFileError("Meta desconhecida.")
    if value is not None and value <= 0:
        raise InvalidFileError("Use um valor maior que zero (ou apague a meta).")
    _store(ctx).set(key, value)
    label = "Guardar por mês" if key == "sobra" else "Teto do variável"
    return f"{label}: meta retirada." if value is None else f"{label}: meta salva."
