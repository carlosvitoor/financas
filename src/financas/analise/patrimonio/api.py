"""Porta de entrada do módulo Patrimônio: as entradas certas dos próximos meses e o cofrinho, para quem planeja."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from financas.analise.patrimonio.cash import Flow, Step, plan_cash
from financas.analise.patrimonio.cycles import Event, Pay
from financas.analise.patrimonio.events import OpenBill, extra_income_events, normal_month, salary_events
from financas.analise.patrimonio.service import build as _build
from financas.analise.patrimonio.service import open_bill_readings, save_open_bill
from financas.core.snapshot import remembered
from financas.gastos.api import fixed_expenses

build = remembered("patrimonio")(_build)


def savings_moves(ctx, today: date) -> list[tuple[date, Decimal]]:
    """O que foi para o cofrinho (+) ou saiu dele (-) pelo extrato DEPOIS do saldo que você informou: o que
    aconteceu até aquele dia já está no saldo (a data de corte). A mesma lista para Patrimônio e Plano."""
    return [(f.day, f.amount) for f in build(ctx, today).savings_moves]


def savings_at(ctx, today: date, day: date) -> tuple[Decimal, date | None] | None:
    """Cofrinho na véspera de `day`: o saldo pelo extrato menos o que a Visão do patrimônio prevê tirar dele
    entre o fim do extrato e `day`. Devolve (saldo, último dia do extrato); None se o cofrinho não foi informado."""
    r = build(ctx, today)
    if r.savings is None:
        return None
    after = r.account_day or today
    taken = sum((w.amount for c in r.cycles for w in c.withdrawals if after < w.day < day), Decimal(0))
    return r.savings - taken, r.account_day


@dataclass(frozen=True)
class CashNow:
    account: Decimal  # saldo de hoje: o do extrato mais recente e o que já passou da data depois dele
    savings: Decimal | None  # cofrinho
    events: list[Event]  # entradas e contas certas de hoje em diante
    open_bills: list[OpenBill]  # a fatura aberta de cada cartão
    fgts: Decimal | None = None  # FGTS de hoje
    unread: list[Event] = field(default_factory=list)  # já passou da data, mas o extrato ainda não chegou


@remembered("caixa")
def cash_now(ctx, today: date) -> CashNow:
    """O dinheiro de agora e o que entra e sai daqui para a frente."""
    r = build(ctx, today)
    events = [e for c in r.cycles for e in (*c.salary, *c.extras, *c.bills)]
    ahead = sorted((e for e in events if e.day >= today), key=lambda e: (e.day, e.amount < 0))
    unread = sorted((e for e in events if e.day < today), key=lambda e: (e.day, e.amount < 0))
    account = (r.account or Decimal(0)) + sum((e.amount for e in unread), Decimal(0))
    return CashNow(account, r.savings, ahead, list(r.open_bills), r.fgts, unread)


def _fixed_info(ctx, today: date) -> dict[str, dict]:
    """De cada conta fixa: id, pagamentos dos últimos meses e para quem, para a tela mostrar de onde vem o valor."""
    report = fixed_expenses(ctx, today)
    return {
        item.name: {
            "fixed_id": item.id,
            "paid": tuple((m, v) for m, v in zip(report.months, item.history, strict=False) if v),
            "payers": tuple(f"{name} ({origin})" for _, name, origin in item.payers),
        }
        for item in report.items
        if not item.hidden
    }


def _flows(ctx, cash: CashNow, today: date) -> list[Flow]:
    """Entradas e saídas certas até a véspera do primeiro adiantamento depois de 3 semanas. Fatura entra só com o
    que está nela de verdade (ou cobrança fixa que ainda cai antes de fechar): gasto futuro não é reservado."""
    advances = [e.day for e in cash.events if e.pay is Pay.ADVANCE and e.day > today + timedelta(days=21)]
    until = advances[0] - timedelta(days=1) if advances else today + timedelta(days=45)
    fixed = _fixed_info(ctx, today)
    out = []
    for e in (*cash.unread, *cash.events):
        if e.day > until:
            break
        extra = fixed.get(e.label, {}) if e.kind == "conta fixa" else {}
        regular = e.pay in (Pay.ADVANCE, Pay.PAYROLL)
        out.append(Flow(e.day, e.label.split(" · vence")[0], e.amount, regular, detail=e.detail, **extra))
    return out


@remembered("o-que-fazer")
def cash_steps(ctx, today: date) -> tuple[CashNow, list[Step]]:
    """O dinheiro de agora e o que fazer com cada entrada até a véspera do primeiro adiantamento depois de 3
    semanas. A mesma lista para o Início e para o Plano (mês de hoje)."""
    cash = cash_now(ctx, today)
    statement = cash.account - sum((e.amount for e in cash.unread), Decimal(0))  # o que passou entra como passo
    return cash, plan_cash(statement, _flows(ctx, cash, today))


def upcoming(ctx, today: date) -> list[Event]:
    """Entradas e contas certas de hoje em diante (salário, extras, faturas, contas fixas), na ordem das datas."""
    return cash_now(ctx, today).events


__all__ = [
    "CashNow",
    "Event",
    "Flow",
    "OpenBill",
    "Pay",
    "Step",
    "cash_now",
    "cash_steps",
    "extra_income_events",
    "normal_month",
    "open_bill_readings",
    "salary_events",
    "save_open_bill",
    "savings_at",
    "savings_moves",
    "upcoming",
]
