"""Painel: o mês inteiro contra as suas duas metas, e as leituras que mais pesam em reais.

- Sobra = tudo que entrou menos tudo que saiu (negócios junto). Dinheiro posto ou tirado do cofrinho e
  transferência entre contas suas não contam. No mês atual: o que já aconteceu + o que já está contratado
  até o fim do mês (salário, fixas, faturas), como no Mês a mês.
- Teto = só o variável: o pessoal da fatura do mês (Cartões) + o que saiu na Conta corrente. Fixas não entram.
- Leituras: as duas metas primeiro; depois as maiores em reais (sem média: só o que aconteceu e o que já
  está contratado), até 5, cada uma levando à tela de onde vem.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.analise.conta.api import ACCOUNT, CARDS, FIXED, ML, RESALE, SALARY, SAVINGS, THERAPY
from financas.analise.mes.api import ENTRADA, SAIDA, Event
from financas.core.money import brl
from financas.core.months import shift

ZERO = Decimal(0)
SALARY_KINDS = ("salario", "13", "banco_horas")
P_SALARY, P_CARD, P_FIXED, P_ACCOUNT, P_ML, P_RESALE = (
    "Salário",
    "Cartão",
    "Despesas fixas",
    "Conta corrente",
    "Mercado Livre",
    "Revenda",
)
FROM_BUCKET = {
    ACCOUNT: P_ACCOUNT,
    ML: P_ML,
    RESALE: P_RESALE,
    THERAPY: "Ajuda da terapia",
    FIXED: P_FIXED,
    CARDS: P_CARD,
    SALARY: P_SALARY,
    SAVINGS: "Rendimentos",
}
SCREEN = {P_ML: "mercado-livre", P_RESALE: "revenda"}
EXTRA_INCOME = {"13": ("13º salário", "salario"), "banco_horas": ("Banco de horas", "banco-horas")}
SOON = 3  # parcelas que acabam nos próximos 3 meses
LIMIT = 5  # leituras na tela
SHOWN = 3  # nomes citados numa leitura


@dataclass(frozen=True)
class Goals:
    save: Decimal | None = None  # quanto sobrar por mês
    cap: Decimal | None = None  # teto do gasto variável no mês


@dataclass
class Part:
    label: str
    done: Decimal = ZERO  # já aconteceu
    coming: Decimal = ZERO  # já contratado, ainda vem

    @property
    def total(self) -> Decimal:
        return self.done + self.coming


@dataclass(frozen=True)
class Reading:
    tone: str  # ok | warn | info
    title: str
    detail: str
    screen: str  # tela que explica (id do menu)
    weight: Decimal = ZERO  # quanto pesa em reais (ordena as leituras)


@dataclass(frozen=True)
class CardView:
    """O que o Painel usa de Cartões (fatura do mês)."""

    personal: Decimal  # pessoal: faturas fechadas + o que já está preso nas abertas
    open: bool  # alguma fatura do mês ainda aberta: o cartão pode crescer
    top: tuple[str, Decimal] | None  # maior categoria pessoal
    endings: list[tuple[str, list[tuple[str, Decimal]]]]  # (competência, [(compra, parcela)]) do mês e dos seguintes
    subscriptions: list[tuple[str, Decimal]]  # (nome, por mês)
    committed: tuple[Decimal, Decimal | None] | None = None  # fatura do mês ainda por vir: (já presos, mês anterior)


@dataclass(frozen=True)
class AccountView:
    """O que o Painel usa da Conta corrente (o variável do mês)."""

    went_out: Decimal
    change: tuple[str, str, str, Decimal] | None  # (tom, título, detalhe, tamanho) da maior mudança


@dataclass
class Panel:
    today: date
    month: str
    months: list[str]
    future: bool
    current: bool
    goals: Goals
    came_in: Decimal = ZERO
    went_out: Decimal = ZERO
    coming_in: Decimal = ZERO
    coming_out: Decimal = ZERO
    in_parts: list[Part] = field(default_factory=list)
    out_parts: list[Part] = field(default_factory=list)
    card_personal: Decimal = ZERO
    account_out: Decimal = ZERO
    card_open: bool = False
    readings: list[Reading] = field(default_factory=list)

    @property
    def saved(self) -> Decimal:
        """Sobra do que já aconteceu."""
        return self.came_in - self.went_out

    @property
    def expected(self) -> Decimal:
        """Sobra com o que já está contratado até o fim do mês."""
        return self.saved + self.coming_in - self.coming_out

    @property
    def cap_used(self) -> Decimal:
        return self.card_personal + self.account_out


Lookup = Mapping[tuple[date, str, Decimal, str], str]


def part_of(e: Event, lookup: Lookup) -> str:
    if e.kind in SALARY_KINDS:
        return P_SALARY
    if e.kind == "fatura":
        return P_CARD
    if e.kind == "conta_fixa":
        return P_FIXED
    if e.kind == "mercado_livre":
        return P_ML
    if e.kind == "revenda":
        return P_RESALE
    return FROM_BUCKET.get(lookup.get((e.day, e.direction, e.amount, e.label), ACCOUNT), P_ACCOUNT)


def _parts(events: Sequence[Event], lookup: Lookup, direction: str, happened: tuple[str, ...]) -> list[Part]:
    by: dict[str, Part] = {}
    for e in events:
        if e.direction != direction:
            continue
        p = by.setdefault(part_of(e, lookup), Part(part_of(e, lookup)))
        if e.status in happened:
            p.done += e.amount
        else:
            p.coming += e.amount
    return sorted((p for p in by.values() if p.total), key=lambda p: -p.total)


def _names(items: Sequence[str]) -> str:
    shown = ", ".join(items[:SHOWN])
    return shown + (f" e mais {len(items) - SHOWN}" if len(items) > SHOWN else "")


def _save_reading(p: Panel, name: str) -> Reading | None:
    goal = p.goals.save
    if goal is None:
        return None
    value = p.expected if (p.current or p.future) else p.saved
    diff = value - goal
    gap = f"{brl(abs(diff))} {'acima' if diff >= 0 else 'abaixo'} da meta de {brl(goal)}"
    if p.future:
        title, detail = (
            f"O contratado para {name} deixa {brl(value)}: {gap}",
            "Só o que já se sabe: salário, vendas já feitas, fixas e cartão já comprometido.",
        )
    elif p.current:
        title = f"Fecha o mês com {brl(value)}: {gap}"
        detail = (
            f"Até hoje entrou {brl(p.came_in)} e saiu {brl(p.went_out)}. Ainda entra {brl(p.coming_in)} e sai "
            f"{brl(p.coming_out)} do que já está contratado (salário, fixas, faturas)."
        )
    else:
        title, detail = f"Sobrou {brl(value)}: {gap}", f"Entrou {brl(p.came_in)} e saiu {brl(p.went_out)}."
    return Reading("ok" if diff >= 0 else "warn", title, detail, "mes", abs(diff))


def _cap_reading(p: Panel, card_name: str) -> Reading | None:
    cap = p.goals.cap
    if cap is None:
        return None
    room = cap - p.cap_used
    parts = f"Cartão pessoal (fatura de {card_name}) {brl(p.card_personal)} + Conta corrente {brl(p.account_out)}."
    if p.card_open:
        parts += " A fatura ainda está aberta: o cartão pode crescer."
    if room >= 0:
        title, tone = f"Cabem {brl(room)} no teto do variável", "ok"
    else:
        title, tone = f"Passou {brl(-room)} do teto do variável", "warn"
        if p.goals.save is not None:
            parts += " Isso sai direto da sobra."
    screen = "cartoes" if p.card_personal >= p.account_out else "conta"
    return Reading(tone, title, f"{brl(p.cap_used)} de {brl(cap)}. {parts}", screen, abs(room))


def _business_reading(p: Panel) -> Reading | None:
    ins = sum((x.done for x in p.in_parts if x.label in SCREEN), ZERO)
    outs = sum((x.done for x in p.out_parts if x.label in SCREEN), ZERO)
    if not ins and not outs:
        return None
    net = ins - outs
    detail = f"Mercado Livre e Revenda trouxeram {brl(ins)} e levaram {brl(outs)} (estoque e pedidos)."
    if p.saved > 0 and net > 0:
        detail += f" É {net / p.saved * 100:.0f}% do que sobrou até agora."
    biggest = max((x for x in p.in_parts + p.out_parts if x.label in SCREEN), key=lambda x: x.done)
    title = f"Negócios {'deixaram' if net >= 0 else 'puxaram'} {brl(abs(net))} no caixa do mês"
    return Reading("ok" if net >= 0 else "info", title, detail, SCREEN[biggest.label], abs(net))


def _endings_reading(p: Panel, card: CardView, name: Callable[[str], str]) -> Reading | None:
    if not card.endings:
        return None
    competence, items = card.endings[0]
    freed = sum((v for _, v in items), ZERO)
    when = "Este mês" if competence == p.month else f"Em {name(competence)}"
    detail = f"A partir de {name(shift(competence, 1))}, {brl(freed)} por mês voltam para você"
    detail += " (direto para a meta de sobra)." if p.goals.save is not None else "."
    title = f"{when} acabam as parcelas de {_names([n for n, _ in items])}"
    return Reading("ok", title, detail, "cartoes", freed)


def _committed_reading(p: Panel, card: CardView, name: Callable[[str], str]) -> Reading | None:
    if not card.committed or not p.future:
        return None
    now, before = card.committed
    detail = "Parcelas e assinaturas que já vão cair nessa fatura; compras novas ainda somam."
    if before is not None and abs(now - before) >= 1:
        word = "a menos" if now < before else "a mais"
        detail = f"{brl(abs(now - before))} {word} que {name(shift(p.month, -1))}. " + detail
    return Reading("ok" if before is not None and now < before else "info",
                   f"Cartão de {name(p.month)} já tem {brl(now)} presos", detail, "cartoes", now)  # fmt: skip


def _card_readings(p: Panel, card: CardView, name: Callable[[str], str]) -> list[Reading]:
    out = []
    if card.top and card.top[1] > 0:
        category, value = card.top
        base = p.goals.cap or card.personal
        share = f"{value / base * 100:.0f}% do {'teto' if p.goals.cap else 'pessoal no cartão'}" if base else ""
        out.append(Reading("info", f"Maior gasto pessoal no cartão: {category}, {brl(value)}", share, "cartoes", value))
    out += [r for r in (_endings_reading(p, card, name), _committed_reading(p, card, name)) if r]
    if card.subscriptions and p.current:  # é um fato fixo: só no mês de hoje, não em todo mês
        monthly = sum((v for _, v in card.subscriptions), ZERO)
        names = _names([n for n, _ in sorted(card.subscriptions, key=lambda s: -s[1])])
        out.append(
            Reading(
                "info",
                f"Assinaturas: {brl(monthly * 12)} por ano",
                f"{brl(monthly)} por mês: {names}.",
                "cartoes",
                monthly,
            )
        )
    return out


def _extra_income(events: Sequence[Event]) -> list[Reading]:
    """13º e banco de horas: dinheiro além do salário normal, no mês em que entra."""
    out = []
    for e in events:
        if e.direction == ENTRADA and e.kind in EXTRA_INCOME:
            label, screen = EXTRA_INCOME[e.kind]
            detail = f"{e.label}: entra em {e.day:%d/%m}, além do salário normal."
            out.append(Reading("ok", f"{label}: {brl(e.amount)} este mês", detail, screen, e.amount))
    return out


def readings(
    p: Panel, card: CardView | None, account: AccountView | None, events: Sequence[Event], name: Callable[[str], str]
) -> list[Reading]:
    pinned = [r for r in (_save_reading(p, name(p.month)), _cap_reading(p, name(p.month))) if r]
    rest: list[Reading] = []
    if account and account.change:
        tone, title, detail, value = account.change
        rest.append(Reading(tone, title, f"Na Conta corrente. {detail}", "conta", value))
    if card:
        rest += _card_readings(p, card, name)
    rest += _extra_income(events)
    business = _business_reading(p)
    if business:
        rest.append(business)
    rest.sort(key=lambda r: -r.weight)
    return (pinned + rest)[:LIMIT]


@dataclass(frozen=True)
class Inputs:
    """Tudo o que o Painel junta para um mês."""

    month: str
    months: list[str]
    events: Sequence[Event]  # os do mês, do Mês a mês
    happened: tuple[str, ...]  # status que já aconteceram
    lookup: Lookup  # lançamento da conta -> tela (Conta corrente)
    goals: Goals
    today: date
    card: CardView | None = None
    account: AccountView | None = None


def build(i: Inputs, name: Callable[[str], str]) -> Panel:
    current = i.month == f"{i.today:%Y-%m}"
    p = Panel(i.today, i.month, i.months, i.month > f"{i.today:%Y-%m}", current, i.goals)
    totals: dict[tuple[str, bool], Decimal] = defaultdict(Decimal)
    for e in i.events:
        totals[(e.direction, e.status in i.happened)] += e.amount
    p.came_in, p.went_out = totals[(ENTRADA, True)], totals[(SAIDA, True)]
    p.coming_in, p.coming_out = totals[(ENTRADA, False)], totals[(SAIDA, False)]
    p.in_parts = _parts(i.events, i.lookup, ENTRADA, i.happened)
    p.out_parts = _parts(i.events, i.lookup, SAIDA, i.happened)
    if i.card:
        p.card_personal, p.card_open = i.card.personal, i.card.open
    if i.account:
        p.account_out = i.account.went_out
    p.readings = readings(p, i.card, i.account, i.events, name)
    return p
