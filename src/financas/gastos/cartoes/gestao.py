"""Gestão dos cartões: um mês de fatura de cada vez, os cartões somados (ou um só), para decidir.

- Negócio x pessoal: o grupo "Negócios" (estoque do Mercado Livre, fornecedores) fica à parte; os números
  de gasto, o teto e "onde cortar" olham só o pessoal.
- Fatura fechada: o que foi gasto (pelo PDF). Fatura que ainda não fechou: só o que já está preso nela
  (parcelas já compradas e assinaturas); o gasto novo do mês não é conhecido antes do PDF.
- Teto: um total para o pessoal do mês e, se quiser, por categoria (guardado em data/cartoes/teto.json).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.core.jsonfile import JsonFile
from financas.core.money import brl
from financas.core.months import clamp, gap, shift
from financas.gastos.cartoes.analysis import (
    HABIT_GROUPS,
    Installment,
    Spend,
    Subscription,
    display_names,
    installments,
    subscriptions,
)
from financas.gastos.cartoes.models import Statement

D = Decimal
ZERO = D(0)
BUSINESS = "Negócios"  # grupo de categorias que é do negócio, não consumo seu
UNCATEGORIZED = "Sem categoria"
WINDOW = 3  # faturas recentes em que se procura assinatura
AHEAD = 6  # meses de compromissos mostrados
FREQUENT = 4  # vezes no mês no mesmo lugar (alimentação, locomoção) para virar hábito
SHOWN = 3


# -- teto ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Budget:
    total: Decimal | None = None
    by_category: dict[str, Decimal] = field(default_factory=dict)


class BudgetStore:
    """O teto do mês (pessoal, no cartão): total e por categoria. Arquivo pequeno, gravado de uma vez."""

    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def load(self) -> Budget:
        if not self._file.exists():
            return Budget()
        raw = self._file.read(dict)
        total = raw.get("total")
        return Budget(
            D(str(total)) if total is not None else None,
            {k: D(str(v)) for k, v in (raw.get("categorias") or {}).items()},
        )

    def set(self, category: str | None, value: Decimal | None) -> Budget:
        """Define (ou tira, com None) o teto total (category None) ou de uma categoria."""
        current = self.load()
        total, by_category = current.total, dict(current.by_category)
        if category is None:
            total = value
        elif value is None:
            by_category.pop(category, None)
        else:
            by_category[category] = value
        data = {
            "total": float(total) if total is not None else None,
            "categorias": {k: float(v) for k, v in sorted(by_category.items())},
        }
        self._file.write(data)
        return Budget(total, by_category)


# -- visão --------------------------------------------------------------------------------


@dataclass(frozen=True)
class CardMonth:
    card: str
    bank: str
    closed: bool  # a fatura deste mês já fechou (há PDF)
    due: date | None
    to_pay: Decimal  # fechada: o boleto; aberta: o que já está preso (parcelas + assinaturas)
    personal: Decimal
    business: Decimal


@dataclass(frozen=True)
class CategoryLine:
    category: str
    group: str
    value: Decimal
    budget: Decimal | None
    count: int


@dataclass(frozen=True)
class Cut:
    tone: str  # warn | info | ok
    title: str
    detail: str
    category: str | None = None  # clicar abre os lançamentos desta categoria


@dataclass(frozen=True)
class Ending:
    name: str
    amount: Decimal


@dataclass(frozen=True)
class Commitment:
    competence: str
    installments: Decimal
    subscriptions: Decimal
    personal: Decimal  # parte pessoal (o que come o teto)
    ending: tuple[Ending, ...]  # compras cuja última parcela é neste mês

    @property
    def total(self) -> Decimal:
        return self.installments + self.subscriptions


@dataclass
class Management:
    month: str
    months: list[str]
    cards: list[CardMonth] = field(default_factory=list)
    personal: Decimal = ZERO  # gasto pessoal nas faturas fechadas do mês
    business: Decimal = ZERO
    to_pay: Decimal = ZERO
    committed_personal: Decimal = ZERO  # nas faturas ainda abertas do mês: parte pessoal já presa
    budget: Budget = field(default_factory=Budget)
    categories: list[CategoryLine] = field(default_factory=list)
    business_lines: list[CategoryLine] = field(default_factory=list)
    cuts: list[Cut] = field(default_factory=list)
    commitments: list[Commitment] = field(default_factory=list)
    subscriptions: list[Subscription] = field(default_factory=list)
    spends: list[Spend] = field(default_factory=list)  # lançamentos das faturas fechadas do mês
    names: dict[str, str] = field(default_factory=dict)

    @property
    def open(self) -> bool:
        """Algum cartão do mês ainda não fechou a fatura."""
        return any(not c.closed for c in self.cards)

    @property
    def room(self) -> Decimal | None:
        """Quanto do teto ainda cabe: teto − gasto pessoal fechado − o que já está preso nas faturas abertas."""
        if self.budget.total is None:
            return None
        return self.budget.total - self.personal - self.committed_personal


def _is_business(sp: Spend) -> bool:
    return sp.group == BUSINESS


def _per_card_subscriptions(spends: Sequence[Spend], statements: Sequence[Statement]) -> dict[str, list[Subscription]]:
    out: dict[str, list[Subscription]] = {}
    for card in {s.card for s in statements}:
        mine = [sp for sp in spends if sp.card == card]
        window = sorted({s.competence for s in statements if s.card == card})[-(WINDOW + 1) :]
        out[card] = subscriptions(mine, window)
    return out


def _parcel_category(spends: Sequence[Spend]) -> dict[str, tuple[str, str]]:
    """Categoria e grupo mais recentes de cada estabelecimento (para saber se a parcela é pessoal)."""
    out: dict[str, tuple[str, str]] = {}
    for sp in sorted(spends, key=lambda sp: sp.txn.day):
        out[sp.txn.merchant] = (sp.category, sp.group)
    return out


class _Ahead:
    """O que já está preso nas faturas que ainda não fecharam: parcelas da última fatura + assinaturas."""

    def __init__(self, statements: Sequence[Statement], spends: Sequence[Spend], tax_group) -> None:
        self.last = {}
        for s in statements:
            if s.card not in self.last or s.due > self.last[s.card].due:
                self.last[s.card] = s
        names = display_names(spends)
        self.parcels: dict[str, list[Installment]] = {c: installments(s, names) for c, s in self.last.items()}
        self.subs = _per_card_subscriptions(spends, statements)
        self.kind = _parcel_category(spends)
        self.tax_group = tax_group

    def _personal(self, merchant: str, category: str | None = None) -> bool:
        if category is not None:
            return self.tax_group(category) != BUSINESS
        return self.kind.get(merchant, ("", ""))[1] != BUSINESS

    def for_card(self, card: str, competence: str) -> Commitment | None:
        last = self.last.get(card)
        if last is None or competence <= last.competence:
            return None
        offset = gap(last.competence, competence)
        parcels = [p for p in self.parcels[card] if 1 <= offset <= p.remaining]
        subs = self.subs.get(card, [])
        p_total = sum((p.amount for p in parcels), ZERO)
        s_total = sum((s.monthly for s in subs), ZERO)
        personal = sum((p.amount for p in parcels if self._personal(p.merchant)), ZERO) + sum(
            (s.monthly for s in subs if self._personal(s.merchant, s.category)), ZERO
        )
        ending = tuple(Ending(p.name, p.amount) for p in parcels if offset == p.remaining)
        return Commitment(competence, p_total, s_total, personal, ending)


def build(
    statements: Sequence[Statement],
    spends: Sequence[Spend],
    budget: Budget,
    month: str | None,
    tax_group,
) -> Management:
    """O mês pedido (o da fatura mais recente, se nenhum), com os cartões de `statements` somados.

    `tax_group(categoria) -> grupo` diz o grupo de uma categoria (para assinaturas sem lançamento no mês).
    """
    if not statements:
        return Management(month or "", [], budget=budget)
    closed_months = sorted({s.competence for s in statements})
    ahead = _Ahead(statements, spends, tax_group)
    newest = max(s.competence for s in ahead.last.values())
    months = [*closed_months, *(shift(newest, i) for i in range(1, AHEAD + 1))]
    month = month if month in months else closed_months[-1]
    v = Management(month, months, budget=budget, names=display_names(spends))
    v.subscriptions = sorted(
        (s for subs in ahead.subs.values() for s in subs if tax_group(s.category) != BUSINESS), key=lambda s: -s.monthly
    )

    by_month: dict[tuple[str, str], Statement] = {(s.card, s.competence): s for s in statements}
    for card, last in sorted(ahead.last.items()):
        s = by_month.get((card, month))
        if s is not None:
            mine = [sp for sp in spends if sp.card == card and sp.competence == month]
            business = sum((sp.txn.amount for sp in mine if _is_business(sp)), ZERO)
            personal = sum((sp.txn.amount for sp in mine if not _is_business(sp)), ZERO)
            v.cards.append(CardMonth(card, s.bank, True, s.due, s.total, personal, business))
            v.spends += mine
            continue
        c = ahead.for_card(card, month)
        if c is None:
            continue  # mês antes da primeira fatura deste cartão
        year, mon = int(month[:4]), int(month[5:])
        due = clamp(year, mon, last.due.day)
        v.cards.append(CardMonth(card, last.bank, False, due, c.total, c.personal, c.total - c.personal))
        v.committed_personal += c.personal
    closed = [c for c in v.cards if c.closed]
    v.personal = sum((c.personal for c in closed), ZERO)
    v.business = sum((c.business for c in closed), ZERO)
    v.to_pay = sum((c.to_pay for c in v.cards), ZERO)

    v.categories, v.business_lines = _categories(v.spends, budget, tax_group)
    v.commitments = [_commitment(ahead, shift(newest, i)) for i in range(1, AHEAD + 1)]
    v.cuts = _cuts(v)
    return v


def _categories(
    month_spends: Sequence[Spend], budget: Budget, tax_group
) -> tuple[list[CategoryLine], list[CategoryLine]]:
    values: dict[str, Decimal] = defaultdict(lambda: ZERO)
    counts: dict[str, int] = defaultdict(int)
    groups: dict[str, str] = {}
    for sp in month_spends:
        values[sp.category] += sp.txn.amount
        counts[sp.category] += 1
        groups[sp.category] = sp.group
    # categoria com teto aparece mesmo sem gasto no mês (para ver que ainda cabe tudo)
    names = set(values) | set(budget.by_category)
    lines = [
        CategoryLine(
            c,
            groups.get(c) or tax_group(c),
            values.get(c, ZERO),
            budget.by_category.get(c),
            counts.get(c, 0),
        )
        for c in names
    ]
    lines.sort(key=lambda line: -line.value)
    personal = [line for line in lines if line.group != BUSINESS]
    business = [line for line in lines if line.group == BUSINESS and line.value]
    return personal, business


def _commitment(ahead: _Ahead, competence: str) -> Commitment:
    parts = [c for card in sorted(ahead.last) if (c := ahead.for_card(card, competence))]
    return Commitment(
        competence,
        sum((c.installments for c in parts), ZERO),
        sum((c.subscriptions for c in parts), ZERO),
        sum((c.personal for c in parts), ZERO),
        tuple(e for c in parts for e in c.ending),
    )


# -- onde cortar --------------------------------------------------------------------------


def _cuts(v: Management) -> list[Cut]:
    out: list[Cut] = []
    out += _budget_cuts(v)
    out += _habits(v)
    out += _subscriptions(v)
    pending = [sp for sp in v.spends if sp.category == UNCATEGORIZED]
    if pending:
        total = sum((sp.txn.amount for sp in pending), ZERO)
        out.append(Cut("info", f"{brl(total)} sem categoria", f"{len(pending)} lançamento(s): classifique para a análise ficar certa.", UNCATEGORIZED))  # fmt: skip
    return out


def _budget_cuts(v: Management) -> list[Cut]:
    out: list[Cut] = []
    b = v.budget
    if b.total is not None and v.cards:
        used = v.personal + v.committed_personal
        if used > b.total:
            out.append(Cut("warn", f"Passou do teto em {brl(used - b.total)}",
                           f"pessoal {brl(used)} contra o teto de {brl(b.total)}."))  # fmt: skip
        elif v.open:
            out.append(Cut("ok", f"Cabem {brl(b.total - used)} de compras novas",
                           f"teto {brl(b.total)}; {brl(v.committed_personal)} já presos em parcelas e assinaturas"
                           + (f" e {brl(v.personal)} já gastos" if v.personal else "") + "."))  # fmt: skip
    out.extend(
        Cut("warn", f"{line.category} passou do teto em {brl(line.value - line.budget)}",
            f"{brl(line.value)} contra {brl(line.budget)}.", line.category)
        for line in v.categories
        if line.budget is not None and line.value > line.budget
    )  # fmt: skip
    return out


def _habits(v: Management) -> list[Cut]:
    places: dict[str, list[Spend]] = defaultdict(list)
    for sp in v.spends:
        if sp.group in HABIT_GROUPS and sp.txn.kind == "compra" and not _is_business(sp):
            places[sp.txn.merchant].append(sp)
    found = sorted(
        ((m, items) for m, items in places.items() if len(items) >= FREQUENT),
        key=lambda x: -sum((sp.txn.amount for sp in x[1]), ZERO),
    )
    out = []
    for merchant, items in found[:SHOWN]:
        total = sum((sp.txn.amount for sp in items), ZERO)
        name = v.names.get(merchant, merchant)
        out.append(Cut("info", f"{name}: {len(items)} vezes, {brl(total)}",
                       f"uns {brl(total / len(items))} cada ({items[0].category}).", items[0].category))  # fmt: skip
    return out


def _subscriptions(v: Management) -> list[Cut]:
    personal = v.subscriptions  # só as pessoais (as do negócio ficam fora)
    if not personal:
        return []
    monthly = sum((s.monthly for s in personal), ZERO)
    names = ", ".join(s.name for s in personal[:SHOWN]) + (
        f" e mais {len(personal) - SHOWN}" if len(personal) > SHOWN else ""
    )
    return [Cut("info", f"Assinaturas: {brl(monthly * 12)} por ano", f"{brl(monthly)} por mês: {names}.")]
