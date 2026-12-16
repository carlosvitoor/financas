"""O que é certo nos próximos meses, buscado nos outros módulos: salário, faturas e contas fixas.

Cada função devolve eventos datados (`Event`); o cálculo do caixa fica em cycles.py.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from financas.analise.patrimonio.cycles import Event, Pay
from financas.analise.patrimonio.store import Saved
from financas.core.errors import AppError
from financas.core.money import brl
from financas.core.months import clamp, month_start
from financas.core.payroll import payday
from financas.core.preferences import WEEKDAYS
from financas.trabalho.api import ADVANCE, PAYROLL

NEAR_DAYS = 3
ADVANCE_UNTIL = 20  # salário que cai até este dia é o adiantamento; depois, a folha

D = Decimal


@dataclass
class OpenBill:
    card: str
    bank: str
    due: date
    closing: date | None  # fechamento estimado
    certain: Decimal  # parcelas + cobranças fixas
    informed: Saved  # parcial informado por você (vale até a fatura fechar)


def _business_before(d: date, calendar) -> date:
    while not calendar.is_business_day(d):
        d -= timedelta(days=1)
    return d


def _pay(entry) -> Pay:
    if getattr(entry.category, "value", entry.category) != "salario":
        return Pay.EXTRA
    return Pay.ADVANCE if entry.label == ADVANCE else Pay.PAYROLL


def merge_announced(projected: list[Event], announced: list[Event]) -> list[Event]:
    """O que o banco anuncia toma o lugar do previsto: o salário do mesmo dia (até 3 dias de diferença), senão a
    folha do mês. 13º e outros extras só se o valor também bate: o adiantamento do dia 15 não é o 13º do dia 18."""
    out = list(projected)
    merged = []
    for a in announced:
        advance = a.day.day <= ADVANCE_UNTIL
        near = [
            e
            for e in out
            if abs((e.day - a.day).days) <= NEAR_DAYS
            and (e.pay is not Pay.EXTRA or abs(e.amount - a.amount) <= a.amount * D("0.02"))
        ]
        same = near or [
            e
            for e in out
            if not advance and (e.day.year, e.day.month) == (a.day.year, a.day.month) and e.pay is Pay.PAYROLL
        ]
        if same:
            hit = min(same, key=lambda e: abs((e.day - a.day).days))
            out.remove(hit)
            merged.append(
                Event(a.day, hit.label, a.amount, a.kind, "anunciado pelo banco como lançamento futuro", hit.pay)
            )
        else:
            merged.append(replace(a, label=ADVANCE, pay=Pay.ADVANCE) if advance else a)
    return out + merged


def normal_month(ctx, year: int) -> tuple[Decimal, Decimal] | None:
    """(adiantamento, folha) de um mês sem extras, pelo salário-base: a mesma conta da tela Mês a mês. Um desconto
    que só aconteceu num mês (coparticipação médica) não se repete nos seguintes."""
    from financas.trabalho.api import salary_service_with

    try:
        basis = salary_service_with(ctx, bank_projection=False).report(year).basis
    except AppError:
        return None
    return (basis.advance, basis.folha_net()) if basis else None


def salary_events(ctx, after: date, until: date, announced: list[Event]) -> list[Event]:
    from financas.trabalho.api import present_salary
    from financas.trabalho.api import salary_service as get_service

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
    out = merge_announced(out, announced)

    # depois do que os holerites preveem: o salário de um mês normal, nos dias de sempre
    normal = normal_month(ctx, after.year)
    if normal:
        advance, payroll = normal
        covered = {(e.day.year, e.day.month) for e in out}
        month = month_start(after, 1)
        while month <= until:
            if (month.year, month.month) not in covered:
                adv_day = _business_before(date(month.year, month.month, 15), ctx.calendar)
                pay_day = payday(month.year, month.month, ctx.calendar, ctx.settings.payroll.december_payday)
                out += [
                    Event(adv_day, ADVANCE, advance, "salário", "valor do mês normal", Pay.ADVANCE),
                    Event(pay_day, PAYROLL, payroll, "salário", "valor do mês normal", Pay.PAYROLL),
                ]
            month = month_start(month, 1)
    return [e for e in out if after < e.day <= until]


def card_events(ctx, after: date, until: date, informed: dict[str, Saved]) -> tuple[list[Event], list[OpenBill]]:
    from financas.gastos.api import (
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
    from financas.gastos.api import fixed_expenses as fixed_build

    fixed_by_card: dict[str, Decimal] = defaultdict(Decimal)
    fixed_names: dict[str, list[str]] = defaultdict(list)
    fixed_days: dict[str, list[tuple[int, Decimal]]] = defaultdict(list)  # (dia em que costuma cobrar, valor)
    for item in fixed_build(ctx, after).items:
        latest = item.payers[0][2] if item.payers else ""
        if not item.hidden and latest.startswith("Cartão "):
            fixed_by_card[latest.removeprefix("Cartão ")] += item.monthly
            fixed_names[latest.removeprefix("Cartão ")].append(f"{item.name} {item.monthly:.2f}")
            fixed_days[latest.removeprefix("Cartão ")].append((item.last_day.day, item.monthly))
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
            due = clamp(y, m, last.due.day)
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
                if mine and mine.value is not None and mine.day and mine.day > (last.closing or last.due):
                    # você disse quanto já está nela: soma só o que ainda vai cobrar até fechar
                    to_come = charges_between(fixed_days.get(last.bank, []), mine.day, closing or due)
                    value = mine.value + row["installments"] + to_come
                    opened[-1] = OpenBill(card, last.bank, due, closing, value, mine)
                    detail = f"você pagou o que tinha: {brl(mine.value)} nela em {mine.day:%d/%m}, mais {brl(to_come)} de cobranças fixas que caem até fechar"
            if value > 0:
                out.append(Event(due, f"{name} · vence {due:%d/%m}", -value, "fatura", detail))
    return out, opened


def charges_between(charges: list[tuple[int, Decimal]], after: date, until: date) -> Decimal:
    """Cobranças mensais (dia do mês, valor) que caem depois de `after` até `until`."""
    total = D(0)
    day = after + timedelta(days=1)
    while day <= until:
        last = clamp(day.year, day.month, 31).day
        total += sum((v for d, v in charges if min(d, last) == day.day), D(0))
        day += timedelta(days=1)
    return total


def fixed_bill_events(ctx, account, after: date, until: date, today: date) -> list[Event]:
    """Contas fixas pagas pela conta, no dia em que você costuma pagar (mediana dos últimos pagamentos)."""
    from financas.gastos.api import fixed_expenses as fixed_build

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
        if item.schedule:  # sessões semanais: o mesmo cálculo das Despesas fixas (sessões do mês x preço)
            price, prev = weekly.get(item.name), days[-1]
            for due, sessions, value in item.schedule:
                if after < due <= until:
                    weekday = WEEKDAYS[ctx.preferences().session_weekday(item.name) or 0]
                    detail = f"{sessions} sessões x {brl(price or 0)}: as {weekday}s desde o Pix de {prev:%d/%m}; costuma pagar por volta do dia {typical}"
                    if price and value != price * sessions:
                        detail = "valor da cobrança que você informou"
                    out.append(Event(due, item.name, -value, "conta fixa", detail))
                prev = due
            continue
        month = date(after.year, after.month, 1)
        while month <= until:
            due = clamp(month.year, month.month, typical)
            if after < due <= until and (due.year, due.month) not in paid_months:
                out.append(
                    Event(due, item.name, -item.monthly, "conta fixa", f"costuma sair por volta do dia {typical}")
                )
            month = month_start(month, 1)
    return out


def extra_income_events(ctx, after: date, until: date) -> list[Event]:
    """Extras certos que os holerites do ano ainda não preveem: hora extra já batida que cai no ano seguinte
    e vendas do Mercado Livre já feitas, no dia em que o dinheiro libera. Voltam para o cofrinho."""
    from financas.mercado_livre.api import sale_releases
    from financas.trabalho.api import bank_hours_service, salary_service_with

    out: list[Event] = []
    try:
        basis = salary_service_with(ctx, bank_projection=False).report(after.year).basis
        payments = bank_hours_service(ctx, projection=False).report().payments
    except AppError:
        basis, payments = None, []
    for pay in payments:
        # o ano dos holerites (after.year) já traz a hora extra dele em salary_events
        if basis and pay.pay_date.year > after.year and after < pay.pay_date <= until and pay.gross > 0:
            net = basis.folha_net(D(pay.gross)) - basis.folha_net()  # o que a hora extra soma, já sem IR/INSS
            out.append(
                Event(pay.pay_date, "Hora extra (banco de horas)", net, "salário", "horas já batidas", Pay.EXTRA)
            )
    try:
        releases = sale_releases(ctx)
    except AppError:
        releases = []
    out += [
        Event(r.day, "Mercado Livre", r.amount, "mercado livre", f"{r.label} · libera no Mercado Pago", Pay.EXTRA)
        for r in releases
        if after < r.day <= until
    ]
    return out
