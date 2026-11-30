"""O que é certo nos próximos meses, buscado nos outros módulos: salário, faturas e contas fixas.

Cada função devolve eventos datados (`Event`); o cálculo do caixa fica em cycles.py.
"""

from __future__ import annotations

import statistics
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from financas.core.errors import AppError
from financas.core.payroll import payday
from financas.modules.patrimonio.cycles import Event, Pay
from financas.modules.patrimonio.store import Saved
from financas.modules.salario.api import ADVANCE, PAYROLL

D = Decimal


@dataclass
class OpenBill:
    card: str
    bank: str
    due: date
    closing: date | None  # fechamento estimado
    certain: Decimal  # parcelas + cobranças fixas
    informed: Saved  # parcial informado por você (vale até a fatura fechar)


def add_months(d: date, n: int) -> date:
    index = d.year * 12 + d.month - 1 + n
    return date(index // 12, index % 12 + 1, 1)


def _clamp(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, monthrange(year, month)[1]))


def _business_before(d: date, calendar) -> date:
    while not calendar.is_business_day(d):
        d -= timedelta(days=1)
    return d


def _pay(entry) -> Pay:
    if getattr(entry.category, "value", entry.category) != "salario":
        return Pay.EXTRA
    return Pay.ADVANCE if entry.label == ADVANCE else Pay.PAYROLL


def salary_events(ctx, after: date, until: date, announced: list[Event]) -> list[Event]:
    from financas.modules.extrato.api import salary_statement
    from financas.modules.salario.api import present_salary
    from financas.modules.salario.api import salary_service as get_service

    service = get_service(ctx)
    out: list[Event] = []
    try:
        entries = present_salary(
            service.report(after.year), service.years(), ctx.settings.payroll.hours_divisor
        ).entries
        out = [
            Event(e.day, e.label, D(str(e.net)), "salário", "previsto pelos holerites", _pay(e))
            for e in entries
            if e.projected and after < e.day <= until
        ]
    except AppError:
        pass
    announced_months = {(a.day.year, a.day.month) for a in announced}
    out = [e for e in out if not ((e.day.year, e.day.month) in announced_months and e.pay is Pay.PAYROLL)]
    out += announced

    # depois do que os holerites preveem: o salário de um mês normal, nos dias de sempre
    from financas.modules.economia.api import normal_salary

    normal = normal_salary(ctx, after.year)
    if normal:
        total = normal[0]
        advances = [
            d.amount
            for d in salary_statement(ctx, after.year).deposits
            if d.payslip and d.payslip.kind.value == "adiantamento"
        ]
        advance = advances[-1] if advances else total * D("0.54")
        covered = {(e.day.year, e.day.month) for e in out}
        month = add_months(after, 1)
        while month <= until:
            if (month.year, month.month) not in covered:
                adv_day = _business_before(date(month.year, month.month, 15), ctx.calendar)
                pay_day = payday(month.year, month.month, ctx.calendar, ctx.settings.payroll.december_payday)
                out += [
                    Event(adv_day, ADVANCE, advance, "salário", "valor do mês normal", Pay.ADVANCE),
                    Event(pay_day, PAYROLL, total - advance, "salário", "valor do mês normal", Pay.PAYROLL),
                ]
            month = add_months(month, 1)
    return [e for e in out if after < e.day <= until]


def card_events(ctx, after: date, until: date, informed: dict[str, Saved]) -> tuple[list[Event], list[OpenBill]]:
    from financas.modules.cartoes.api import (
        card_rules,
        categorize,
        commitments,
        display_names,
        installments,
        load_cards,
    )

    cards = load_cards(ctx)
    rules = card_rules(ctx)
    by_card = defaultdict(list)
    for s in cards.statements:
        by_card[s.card].append(s)
    # cobranças fixas no cartão (Despesas fixas, respeitando o "não é fixa"), no cartão do último pagamento
    from financas.modules.fixas.api import fixed_expenses as fixed_build

    fixed_by_card: dict[str, Decimal] = defaultdict(Decimal)
    fixed_names: dict[str, list[str]] = defaultdict(list)
    for item in fixed_build(ctx, after).items:
        latest = item.payers[0][2] if item.payers else ""
        if not item.hidden and latest.startswith("Cartão "):
            fixed_by_card[latest.removeprefix("Cartão ")] += item.monthly
            fixed_names[latest.removeprefix("Cartão ")].append(f"{item.name} {item.monthly:.2f}")
    out, opened = [], []
    for card, statements in by_card.items():
        last = statements[-1]
        name = f"Fatura {last.bank}"
        if last.due > after and last.due <= until:
            out.append(
                Event(
                    last.due,
                    f"{name} · vence {last.due:%d/%m}",
                    -last.total,
                    "fatura",
                    f"fechada em {last.closing:%d/%m}: valor exato" if last.closing else "fechada: valor exato",
                )
            )
        spends = categorize(statements, rules, ctx.taxonomy())
        names = display_names(spends)
        plan = commitments({card: last.competence}, installments(last, names), [], months=4)
        gap = (last.due - last.closing).days if last.closing else None
        for i, row in enumerate(plan):
            y, m = int(row["competence"][:4]), int(row["competence"][5:])
            due = _clamp(y, m, last.due.day)
            closing = due - timedelta(days=gap) if gap is not None else None
            subs = fixed_by_card.get(last.bank, D(0))
            certain = row["installments"] + subs
            subs_txt = (
                f"cobranças fixas {subs:.2f} ({', '.join(fixed_names[last.bank])})" if subs else "sem cobranças fixas"
            )
            if not (after < due <= until):
                continue
            detail = (
                f"ainda não fechou: parcelas {row['installments']:.2f} + {subs_txt}; o que você comprar até {closing:%d/%m} soma a isso"
                if closing
                else f"ainda não fechou: parcelas {row['installments']:.2f} + {subs_txt}; compras novas somam a isso"
            )
            value = certain
            mine = informed.get(card)
            if i == 0:  # a fatura aberta agora: dá para informar quanto já está nela
                opened.append(OpenBill(card, last.bank, due, closing, certain, mine or Saved()))
                if (
                    mine
                    and mine.value is not None
                    and mine.day
                    and mine.day > (last.closing or last.due)
                    and mine.value > certain
                ):
                    value = mine.value
                    detail = f"aberta: você informou {mine.value:.2f} em {mine.day:%d/%m}; compras até o fechamento somam a isso"
            if value > 0:
                out.append(Event(due, f"{name} · vence {due:%d/%m}", -value, "fatura", detail))
    return out, opened


def fixed_bill_events(ctx, account, after: date, until: date, today: date) -> list[Event]:
    """Contas fixas pagas pela conta, no dia em que você costuma pagar (mediana dos últimos pagamentos)."""
    from financas.modules.fixas.api import fixed_expenses as fixed_build

    days_by_key: dict[str, list[date]] = defaultdict(list)
    for m in account.moves:
        if m.direction == "saida":
            days_by_key[m.key].append(m.entry.day)
    out = []
    weekly = ctx.preferences().sessoes_semanais
    for item in fixed_build(ctx, today).items:
        if item.hidden or "Conta corrente" not in item.origins:
            continue
        days = sorted(
            d
            for pid, _, origin in item.payers
            if origin == "Conta corrente"
            for d in days_by_key.get(pid.removeprefix("conta:"), [])
        )
        if not days:
            continue
        typical = int(statistics.median(d.day for d in days[-3:]))
        paid_months = {(d.year, d.month) for d in days}
        if item.name in weekly:  # o Pix paga as sessões semanais desde o Pix anterior
            price, prev = weekly[item.name], days[-1]
            month = add_months(prev, 1)
            while month <= until:
                due = _clamp(month.year, month.month, typical)
                sessions = round((due - prev).days / 7)
                if after < due <= until:
                    out.append(
                        Event(
                            due,
                            item.name,
                            -price * sessions,
                            "conta fixa",
                            f"{sessions} sessões x {price:.2f} desde o Pix de {prev:%d/%m} (uma por semana); costuma pagar por volta do dia {typical}",
                        )
                    )
                prev, month = due, add_months(month, 1)
            continue
        month = date(after.year, after.month, 1)
        while month <= until:
            due = _clamp(month.year, month.month, typical)
            if after < due <= until and (due.year, due.month) not in paid_months:
                out.append(
                    Event(due, item.name, -item.monthly, "conta fixa", f"costuma sair por volta do dia {typical}")
                )
            month = add_months(month, 1)
    return out
