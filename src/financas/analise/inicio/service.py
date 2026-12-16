"""Junta o que o Início mostra: plano, gastos do dia a dia, próximas entradas e contas, e o que falta enviar."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from financas.analise.inicio.domain import (
    DailySpend,
    Period,
    Reading,
    live_spent,
    period_of,
    spent_in,
)
from financas.analise.patrimonio.api import Event, Step, cash_steps, open_bill_readings
from financas.analise.plano.api import PlanMonth, PlanReport, build_plan_report
from financas.gastos.api import (
    IGNORE,
    OTHER_CARD,
    SAIDA,
    Tag,
    card_rules,
    categorize,
    fixed_expenses,
    load_account,
    load_cards,
)

D = Decimal
ZERO = Decimal(0)
BUSINESS = "Negócios"
UNCATEGORIZED = "Sem categoria"
LATE_DAYS = 7  # extrato mais velho que isso: pedir o novo
BILL_EVERY = 31  # uma fatura fecha a cada ~31 dias


@dataclass
class Home:
    today: date
    plan: PlanReport
    month: PlanMonth | None
    period: Period | None
    spent: Decimal
    spent_until: date | None
    card: str | None  # nome do cartão do dia a dia, se houver um só
    events: list[Event]
    steps: list[Step] = field(default_factory=list)  # o que fazer com cada entrada até o fim do período
    live_day: date | None = None  # dia da última leitura da fatura aberta que entrou no gasto
    account: Decimal = ZERO
    savings: Decimal | None = None
    fgts: Decimal | None = None
    pending: list[tuple[str, str]] = field(default_factory=list)  # (o que fazer, tela onde fazer)


def _daily(ctx, today: date) -> tuple[list[DailySpend], date | None, list[tuple[str, str]], date | None]:
    """Gastos do dia a dia (sem fixas, parcelas, negócios, cofrinho e pagamento de fatura), o último dia lido em
    todas as fontes e o que falta enviar."""
    pending: list[tuple[str, str]] = []
    only = ctx.settings.plano.card
    fixed_ids = {pid for item in fixed_expenses(ctx, today).items for pid, _, _ in item.payers}
    statements = load_cards(ctx).statements
    spends = categorize(statements, card_rules(ctx), ctx.taxonomy())
    tax = ctx.taxonomy()
    out = [
        DailySpend(s.txn.day, s.txn.amount)
        for s in spends
        if s.txn.kind != "pagamento"
        and not s.txn.installment
        and f"{s.card}:{s.txn.merchant}" not in fixed_ids
        and tax.group(s.category, SAIDA) != BUSINESS
        and (only is None or s.card == only)
    ]
    ends = []
    card_closing = None
    for card in sorted({st.card for st in statements}):
        last = max((st for st in statements if st.card == card), key=lambda st: st.due)
        closing = last.closing or last.due
        if only is None or card == only:
            ends.append(closing)
            card_closing = closing
        if (today - closing).days > BILL_EVERY:
            pending.append((f"Enviar a fatura do {last.bank} que fechou depois de {closing:%d/%m}", "cartoes"))
    loose = {s.txn.merchant for s in spends if s.category == UNCATEGORIZED and s.txn.kind != "pagamento"}
    if loose:
        pending.append((f"Classificar {len(loose)} estabelecimento(s) sem categoria", "categorias"))
    loaded, account = load_account(ctx)
    moves = account.moves if account else []
    account_spends = [
        DailySpend(m.entry.day, m.value)
        for m in moves
        if m.direction == SAIDA
        and m.category not in (IGNORE, OTHER_CARD)
        and not m.reason
        and m.tag is not Tag.INVESTMENT
        and f"conta:{m.key}" not in fixed_ids
        and tax.group(m.category, SAIDA) != BUSINESS
    ]
    if only is None:
        out += account_spends
    account_end = max((s.end for s in loaded.statements), default=None)
    if account_end:
        if only is None:
            ends.append(account_end)
        if (today - account_end).days > LATE_DAYS:
            pending.append((f"Enviar o extrato da conta (o último vai até {account_end:%d/%m})", "conta"))
    return out, (min(ends) if ends else None), pending, (card_closing if only else None)


def _readings(ctx) -> list[Reading]:
    """As leituras da fatura aberta do cartão do dia a dia (gravadas pelo Patrimônio: uma fonte só)."""
    card = ctx.settings.plano.card
    return [Reading(day, value) for day, value in open_bill_readings(ctx, card)] if card else []


def build(ctx, today: date) -> Home:
    plan = build_plan_report(ctx, today)
    months = plan.plan.months
    month = next((m for m in months if m.competence == f"{today:%Y-%m}"), months[0] if months else None)
    period = period_of(today, [m.salary_day for m in months])
    daily, read_until, pending, card_closing = _daily(ctx, today)
    spent, spent_until = spent_in(period, daily, read_until) if period else (D(0), None)
    readings = _readings(ctx)
    live = live_spent(readings, period.start, card_closing) if period and ctx.settings.plano.card else None
    if live:
        spent += live[0]
    cash, steps = cash_steps(ctx, today)
    horizon = today + timedelta(days=21)
    events = [e for e in cash.events if e.day <= horizon]
    card = ctx.settings.plano.card
    bank = next((st.bank for st in load_cards(ctx).statements if st.card == card), card)
    home = Home(
        today, plan, month, period, spent, spent_until, bank, events, pending + [(p, "plano") for p in plan.problems]
    )
    home.steps = steps
    home.live_day = live[1] if live else None
    home.account, home.savings, home.fgts = cash.account, cash.savings, cash.fgts
    return home
