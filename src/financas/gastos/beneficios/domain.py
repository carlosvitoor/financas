"""Cartão de benefícios (vale multibenefícios): o que cai por mês em cada categoria e para onde dá para mover.

Tela isolada: os gastos do cartão não são acompanhados, e ele não entra na sobra do mês, no saldo da conta
nem em outra tela (o dinheiro só vale para os usos de cada categoria). O crédito cai no último dia útil do
mês; se for segunda, na sexta antes.

Regras de transferência entre categorias:
- Refeição e Alimentação só trocam entre si;
- Livre manda para qualquer uma, mas nenhuma manda para o Livre;
- as demais (Home office, Mobilidade, Cultura, Educação, Farmácia) trocam livremente entre si.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from financas.core import months
from financas.core.payroll import BusinessCalendar

LABELS = {
    "refeicao": "Refeição",
    "alimentacao": "Alimentação",
    "home_office": "Home office",
    "mobilidade": "Mobilidade",
    "cultura": "Cultura",
    "educacao": "Educação",
    "farmacia": "Farmácia",
    "livre": "Livre",
}
FLEXIBLE = ("home_office", "mobilidade", "cultura", "educacao", "farmacia")
_PAIR = {"refeicao": "alimentacao", "alimentacao": "refeicao"}
MONDAY = 0


def destinations(source: str) -> list[str]:
    """Para quais categorias o saldo de `source` pode ir."""
    if source in _PAIR:
        return [_PAIR[source]]
    if source == "livre":
        return [c for c in LABELS if c != "livre"]
    return [c for c in FLEXIBLE if c != source]


@dataclass(frozen=True)
class BenefitCategory:
    id: str
    label: str
    monthly: Decimal  # crédito por mês (zero: só recebe o que você transferir)
    destinations: tuple[str, ...]


@dataclass(frozen=True)
class Benefit:
    name: str
    total: Decimal
    categories: tuple[BenefitCategory, ...]


def build_benefit(name: str, monthly: Mapping[str, Decimal]) -> Benefit | None:
    """None sem crédito configurado. Categorias desconhecidas são um erro de configuração."""
    unknown = set(monthly) - set(LABELS)
    if unknown:
        raise ValueError(f"Categoria de benefício desconhecida: {', '.join(sorted(unknown))}")
    if not any(monthly.values()):
        return None
    categories = sorted(
        (BenefitCategory(c, label, monthly.get(c, Decimal(0)), tuple(destinations(c))) for c, label in LABELS.items()),
        key=lambda c: -c.monthly,
    )
    return Benefit(name, sum(monthly.values(), Decimal(0)), tuple(categories))


def credit_day(year: int, month: int, calendar: BusinessCalendar) -> date:
    """Último dia útil do mês; se cair numa segunda, o crédito vem no dia útil anterior (a sexta)."""
    day = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    while not calendar.is_business_day(day):
        day -= timedelta(days=1)
    if day.weekday() == MONDAY:
        day -= timedelta(days=1)
        while not calendar.is_business_day(day):
            day -= timedelta(days=1)
    return day


def next_credit(today: date, calendar: BusinessCalendar) -> date:
    day = credit_day(today.year, today.month, calendar)
    if day >= today:
        return day
    year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)  # noqa: PLR2004
    return credit_day(year, month, calendar)


@dataclass(frozen=True)
class BenefitFixed:
    """Despesa fixa paga com o cartão: não sai da conta, por isso fica fora dos totais das Despesas fixas."""

    name: str
    category: str  # categoria do cartão que paga
    amount: Decimal  # valor de cada pagamento
    every: int = 1  # a cada quantos meses
    day: int | None = None  # dia do mês (ou o próximo dia útil)
    first: str | None = None  # "AAAA-MM" de um mês com pagamento (para quem não é todo mês)

    def charge(self, competence: str) -> Decimal:
        """Quanto sai do cartão no mês: o valor nos meses de pagamento, zero nos outros.

        Sem `first` não dá para saber os meses certos: usa o valor por mês."""
        if self.every == 1:
            return self.amount
        if self.first is None:
            return self.monthly
        return self.amount if months.gap(self.first, competence) % self.every == 0 else Decimal(0)

    @property
    def label(self) -> str:
        return LABELS[self.category]

    @property
    def monthly(self) -> Decimal:
        """Valor por mês: o pagamento dividido pelos meses que ele cobre."""
        return (self.amount / self.every).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def next_due(self, today: date, calendar: BusinessCalendar) -> date | None:
        """Próximo pagamento: o dia do mês ou o próximo dia útil (só para quem tem dia certo e é todo mês)."""
        if self.day is None or self.every != 1:
            return None
        year, month = today.year, today.month
        while True:
            day = date(year, month, self.day)
            while not calendar.is_business_day(day):
                day += timedelta(days=1)
            if day >= today:
                return day
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)  # noqa: PLR2004


def build_fixed(items: list[tuple[str, str, Decimal, int, int | None, str | None]]) -> list[BenefitFixed]:
    """(nome, categoria do cartão, valor, a cada quantos meses, dia, mês de um pagamento).

    Categoria desconhecida é erro de configuração."""
    out = []
    for name, category, amount, every, day, first in items:
        if category not in LABELS:
            raise ValueError(f"Categoria de benefício desconhecida na despesa {name}: {category}")
        out.append(BenefitFixed(name, category, amount, max(every, 1), day, first))
    return out


# -- mês a mês ------------------------------------------------------------------------------
# Cada categoria é um saldo separado: o crédito dela menos as contas fixas pagas com ela.
# Categoria sem crédito para a conta fica negativa: o valor precisa vir de outra (ver `destinations`).


@dataclass(frozen=True)
class Charge:
    name: str
    amount: Decimal


@dataclass(frozen=True)
class Slot:
    """Uma categoria num mês: o que cai, as contas fixas dela e o que sobra."""

    id: str
    label: str
    credit: Decimal
    charges: tuple[Charge, ...]
    sources: tuple[str, ...]  # de onde pode vir saldo, se faltar (nomes)

    @property
    def left(self) -> Decimal:
        return self.credit - sum((c.amount for c in self.charges), Decimal(0))


@dataclass(frozen=True)
class MonthUse:
    """Um mês de uso do cartão: o crédito que caiu no fim do mês anterior e cada categoria."""

    competence: str  # mês em que o saldo é usado
    credit_day: date  # quando o crédito caiu (último dia útil do mês anterior)
    slots: tuple[Slot, ...]

    @property
    def left(self) -> Decimal:
        return sum((s.left for s in self.slots), Decimal(0))


def month_uses(
    benefit: Benefit, fixed: list[BenefitFixed], first: str, count: int, calendar: BusinessCalendar
) -> list[MonthUse]:
    """`count` meses a partir de `first` ("AAAA-MM"). Só as categorias com crédito ou com conta fixa."""
    used = {f.category for f in fixed}
    out = []
    for i in range(count):
        competence = months.shift(first, i)
        previous = months.shift(competence, -1)
        slots = tuple(
            Slot(
                c.id,
                c.label,
                c.monthly,
                tuple(
                    Charge(f.name, f.charge(competence)) for f in fixed if f.category == c.id and f.charge(competence)
                ),
                tuple(LABELS[o] for o in LABELS if c.id in destinations(o) and o != c.id),
            )
            for c in benefit.categories
            if c.monthly or c.id in used
        )
        out.append(MonthUse(competence, credit_day(int(previous[:4]), int(previous[5:]), calendar), slots))
    return out
