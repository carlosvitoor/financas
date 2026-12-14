"""Onde economizar: gasto por mês em cada lugar acompanhado (cartões + conta), cada um separado.

Um lugar é achado pelo nome do lançamento (palavras, sem acento, espaço nem símbolo) ou pela categoria.
Os meses vão do começo dos dados até o último lançamento lido; o primeiro e o último podem ser parciais
(cada fonte tem a sua data final: a fatura do cartão e o extrato da conta chegam em dias diferentes).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from financas.core import months

ZERO = Decimal(0)
DAYS_PER_MONTH = Decimal(30)


def cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def norm(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", plain.upper())


@dataclass(frozen=True)
class Watch:
    """Um lugar acompanhado: casa pelo nome (`words`) ou pela categoria (`categories`)."""

    name: str
    words: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()

    def matches(self, text: str, category: str) -> bool:
        if category in self.categories:
            return True
        flat = norm(text)
        return any(norm(w) and norm(w) in flat for w in self.words)


def build_watches(items: Iterable[tuple[str, Sequence[str], Sequence[str]]]) -> list[Watch]:
    return [Watch(name, tuple(words), tuple(categories)) for name, words, categories in items]


@dataclass(frozen=True)
class Spend:
    """Uma saída lida: dia, categoria, texto do lançamento (estabelecimento ou contraparte), valor."""

    day: date
    category: str
    text: str
    amount: Decimal


@dataclass(frozen=True)
class Source:
    """Uma fonte lida (um cartão, a conta) e o último dia que ela cobre (fechamento da fatura, fim do extrato)."""

    spends: tuple[Spend, ...]
    until: date


@dataclass(frozen=True)
class MonthSpend:
    competence: str
    total: Decimal
    count: int
    first: date  # primeiro dia com dados no mês
    last: date  # último dia com dados no mês

    @property
    def partial(self) -> bool:
        start = date(int(self.competence[:4]), int(self.competence[5:]), 1)
        end = months.month_start(start, 1)
        return self.first > start or (end - self.last).days > 1


@dataclass(frozen=True)
class Place:
    name: str
    months: tuple[MonthSpend, ...]
    total: Decimal
    count: int
    pace: Decimal  # por mês, no período lido (total ÷ dias × 30)

    @property
    def ticket(self) -> Decimal | None:
        return cents(self.total / self.count) if self.count else None


@dataclass
class Report:
    since: date | None
    until: date | None
    places: list[Place]
    total_pace: Decimal


def build_report(watches: Sequence[Watch], sources: Sequence[Source], since: date | None) -> Report:
    """O período termina no fim da fonte que acaba primeiro: depois disso uma fonte ainda não foi lida, e o mês
    pareceria mais barato do que foi."""
    sources = [s for s in sources if s.spends and (not since or s.until >= since)]
    if not sources:
        return Report(since, None, [Place(w.name, (), ZERO, 0, ZERO) for w in watches], ZERO)
    start = since or min(x.day for s in sources for x in s.spends)
    end = min(s.until for s in sources)
    spends = [x for s in sources for x in s.spends if start <= x.day <= end]
    span = months.span(f"{start:%Y-%m}", f"{end:%Y-%m}")
    days = Decimal((end - start).days + 1)
    places = []
    for w in watches:
        hits = [s for s in spends if w.matches(s.text, s.category)]
        by_month = []
        for c in span:
            month = [s for s in hits if f"{s.day:%Y-%m}" == c]
            first = max(start, date(int(c[:4]), int(c[5:]), 1))
            last = min(end, _month_end(c))
            by_month.append(MonthSpend(c, sum((s.amount for s in month), ZERO), len(month), first, last))
        total = sum((s.amount for s in hits), ZERO)
        places.append(Place(w.name, tuple(by_month), total, len(hits), cents(total * DAYS_PER_MONTH / days)))
    return Report(start, end, places, sum((p.pace for p in places), ZERO))


def _month_end(competence: str) -> date:
    first = date(int(competence[:4]), int(competence[5:]), 1)
    return date.fromordinal(months.month_start(first, 1).toordinal() - 1)
