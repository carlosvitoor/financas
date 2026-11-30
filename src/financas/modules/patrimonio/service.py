"""Patrimônio: o que você tem (conta, cofrinho, FGTS) e o caixa dos próximos meses só com o que é certo.

- Conta corrente: saldo do último extrato.
- Cofrinho: o saldo que você informou + aplicações - resgates que aparecerem nos extratos depois disso.
- FGTS: o saldo estimado da aba FGTS (não dá para sacar quando quiser; fica à parte do "disponível").
- Caixa pelo calendário do salário, nos próximos 3 meses, só com o certo (eventos: events.py; cálculo: cycles.py):
  entradas: salário anunciado pelo banco, holerites previstos (adiantamento, 13º, folha) e, depois deles,
            o salário de um mês normal nos dias de sempre;
  saídas:   faturas já fechadas no vencimento; das próximas faturas, só parcelas já contratadas e
            assinaturas; contas fixas da conta (aluguel, condomínio, luz...) no dia em que você costuma pagar.
  Quando um vencimento não cabe no que entrou, a diferença sai do cofrinho naquele dia.
  Gastos do dia a dia (mercado, bares, Uber...) não entram: não são certos. O saldo que sobra é para eles.
O que você informa (cofrinho, faturas abertas) fica em store.py.
"""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.core.errors import AppError
from financas.modules.conta.api import Tag, load_account
from financas.modules.patrimonio.cycles import Cycle, Event, Pay, cycles
from financas.modules.patrimonio.events import OpenBill, add_months, card_events, fixed_bill_events, salary_events
from financas.modules.patrimonio.store import Saved, Store

D = Decimal
MONTHS_AHEAD = 3  # os próximos 3 meses inteiros (ex.: extrato até nov -> dez, jan e fev)


@dataclass
class Flow:
    day: date
    label: str
    amount: Decimal


@dataclass
class Report:
    today: date
    account: Decimal | None
    account_day: date | None
    savings: Decimal | None
    savings_informed: Saved
    savings_moves: list[Flow]
    fgts: Decimal | None
    until: date | None = None
    open_bills: list[OpenBill] = field(default_factory=list)
    cycles: list[Cycle] = field(default_factory=list)
    normal_salary: Decimal = D(0)
    problems: list[str] = field(default_factory=list)


# ---- entradas certas ---------------------------------------------------------------------------


# ---- saídas certas --------------------------------------------------------------------------------


# ---- relatório -------------------------------------------------------------------------------------


def build(ctx, today: date) -> Report:
    store = Store(ctx.settings.sources.processed / "patrimonio.json")
    informed = store.load()
    loaded, account = load_account(ctx)
    last = loaded.statements[-1] if loaded.statements else None
    account_now = last.closing if last else None
    account_day = max((s.end for s in loaded.statements), default=None)

    moves: list[Flow] = []
    if account is not None and informed.day:
        for m in account.moves:
            if m.entry.day > informed.day and m.tag is Tag.INVESTMENT:
                moves.append(Flow(m.entry.day, "aplicação" if m.entry.amount < 0 else "resgate", -m.entry.amount))
    savings = (informed.value + sum((f.amount for f in moves), D(0))) if informed.value is not None else None

    try:
        from financas.modules.fgts.api import fgts_service

        fgts = D(str(fgts_service(ctx).report().estimate_today))
    except AppError:  # sem holerite/FGTS informado
        fgts = None

    report = Report(today, account_now, account_day, savings, informed, moves, fgts, problems=list(loaded.problems))
    if account is None or account_now is None or account_day is None:
        return report

    end_month = add_months(account_day, MONTHS_AHEAD)
    until = date(end_month.year, end_month.month, monthrange(end_month.year, end_month.month)[1])
    horizon = add_months(end_month, 1)
    until_events = date(horizon.year, horizon.month, 20)  # o último ciclo vai até a véspera do adiantamento seguinte
    announced = [
        Event(
            e.day,
            "Salário (anunciado pelo banco)",
            e.amount,
            "salário",
            "aparece no extrato como lançamento futuro",
            Pay.PAYROLL,
        )
        for e in loaded.future
        if "SALARIO" in e.description.upper().replace("Á", "A")
    ]
    bills, report.open_bills = card_events(ctx, account_day, until_events, store.open_bills())
    events = (
        salary_events(ctx, account_day, until_events, announced)
        + bills
        + fixed_bill_events(ctx, account, account_day, until_events, today)
    )
    from financas.modules.economia.api import normal_salary

    normal = normal_salary(ctx, account_day.year)
    report.normal_salary = normal[0] if normal else D(0)
    events.sort(key=lambda e: (e.day, e.amount < 0))  # no mesmo dia, o que entra vem antes do que sai
    report.cycles = cycles(events, account_now, savings or D(0), account_day, until)
    if report.cycles:
        until = report.cycles[-1].end
    report.until = until
    return report
