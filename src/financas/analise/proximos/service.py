"""Próximos meses: só o que já está contratado, do mês que vem até a última parcela já comprada.

Por mês: o salário pelo salário-base (adiantamento + folha), a hora extra já confirmada (banco de horas
com as horas já batidas), as despesas fixas pagas pela conta, as parcelas e assinaturas do cartão.
Compras novas não são conhecidas; por isso não há saldo acumulado: a "sobra" de cada mês é comparada
com a média das faturas recentes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from itertools import pairwise

from financas.core.errors import AppError
from financas.gastos.api import fixed_expenses, load_cards
from financas.trabalho.api import bank_hours_service, salary_service_with

D = Decimal
ZERO = D(0)
ACCOUNT = "Conta corrente"
DECEMBER = 12
CARD_MONTHS = 3  # faturas recentes para a média
SHOWN = 3  # alívios (e nomes de compra) mostrados nos insights


@dataclass(frozen=True)
class Month:
    month: str  # "AAAA-MM"
    salary: Decimal  # adiantamento + folha pelo salário-base
    extra: Decimal  # hora extra já confirmada (banco de horas), paga neste mês
    fixed: Decimal  # despesas fixas pagas pela conta
    cards: Decimal  # parcelas já compradas + assinaturas no cartão
    installments: int  # quantas parcelas ainda caem neste mês
    ending: tuple[str, ...] = ()  # compras cuja última parcela é neste mês

    @property
    def committed(self) -> Decimal:
        return self.fixed + self.cards

    @property
    def free(self) -> Decimal:
        """O que sobra depois do que já está comprometido (para o dia a dia e o cartão novo)."""
        return self.salary + self.extra - self.committed


@dataclass(frozen=True)
class Insight:
    tone: str  # ok | warn | info
    title: str
    detail: str


@dataclass
class AheadView:
    today: date
    months: list[Month] = field(default_factory=list)
    card_average: Decimal | None = None  # média das faturas dos últimos meses (todos os cartões)
    owed: Decimal = ZERO  # o que ainda falta pagar das compras parceladas
    parcels: list = field(default_factory=list)  # as compras parceladas (gastos.fixas.Parcel)
    insights: list[Insight] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _br(value: Decimal) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _next(key: str) -> str:
    year, month = int(key[:4]), int(key[5:])
    return f"{year + 1}-01" if month == DECEMBER else f"{year}-{month + 1:02d}"


def _label(key: str) -> str:
    return f"{key[5:]}/{key[:4]}"


def _card_average(ctx) -> Decimal | None:
    by_month: dict[str, Decimal] = {}
    for s in load_cards(ctx).statements:
        by_month[f"{s.due:%Y-%m}"] = by_month.get(f"{s.due:%Y-%m}", ZERO) + s.total
    recent = [by_month[m] for m in sorted(by_month)[-CARD_MONTHS:]]
    return (sum(recent, ZERO) / len(recent)).quantize(D("0.01")) if recent else None


def _salary(ctx, today: date, warnings: list[str]):
    """Salário-base por mês e a hora extra já batida (líquida, na folha em que é paga), por mês ("AAAA-MM")."""
    try:
        basis = salary_service_with(ctx, bank_projection=False).report(today.year).basis
    except AppError as error:
        warnings.append(f"Salário fora da conta: {error.message}")
        return ZERO, {}
    if basis is None:
        return ZERO, {}
    extra: dict[str, Decimal] = {}
    try:
        payments = bank_hours_service(ctx, projection=False).report().payments
    except AppError as error:
        warnings.append(f"Banco de horas fora da conta: {error.message}")
        payments = []
    for p in payments:
        if p.pay_date > today and p.gross > 0:
            net = basis.folha_net(D(p.gross)) - basis.folha_net()  # o que a hora extra soma na folha, já sem IR/INSS
            key = f"{p.pay_date:%Y-%m}"
            extra[key] = extra.get(key, ZERO) + net
    return basis.advance + basis.folha_net(), extra


def build(ctx, today: date) -> AheadView:
    v = AheadView(today)
    try:
        fixed = fixed_expenses(ctx, today)
    except AppError as error:
        v.warnings.append(f"Despesas fixas fora da conta: {error.message}")
        return v
    v.card_average = _card_average(ctx)
    if not fixed.parcels:
        v.warnings.append("Nenhuma compra parcelada em aberto: não há meses à frente com algo já contratado.")
        return v
    v.parcels = sorted(fixed.parcels, key=lambda p: (p.ends, -p.amount))
    v.owed = sum((p.remaining_total for p in fixed.parcels), ZERO)
    last = max(p.ends for p in fixed.parcels)
    pay, extra = _salary(ctx, today, v.warnings)
    visible = [f for f in fixed.items if not f.hidden]
    on_account = [f for f in visible if (f.origins[0] if f.origins else ACCOUNT) == ACCOUNT]
    subs = sum((f.monthly for f in visible if f not in on_account), ZERO)
    monthly_fixed = sum((f.monthly for f in on_account), ZERO)
    key = _next(f"{today:%Y-%m}")
    while key <= last:
        parcels = [p for p in fixed.parcels if p.ends >= key]
        ending = tuple(p.name for p in parcels if p.ends == key)
        cards = sum((p.amount for p in parcels), ZERO) + subs
        v.months.append(Month(key, pay, extra.get(key, ZERO), monthly_fixed, cards, len(parcels), ending))
        key = _next(key)
    v.insights = _insights(v)
    return v


def _insights(v: AheadView) -> list[Insight]:
    out: list[Insight] = []
    months = v.months
    if not months:
        return out
    frees = [m.free for m in months]
    low = min(months, key=lambda m: m.free)
    if v.card_average is not None:
        if low.free < v.card_average:
            gap = v.card_average - low.free
            out.append(Insight(
                "warn",
                f"No ritmo de hoje o cartão não cabe: faltam até {_br(gap)} por mês",
                f"suas faturas somam em média {_br(v.card_average)}; sobra entre {_br(min(frees))} e "
                f"{_br(max(frees))}. O aperto maior é {_label(low.month)}.",
            ))  # fmt: skip
        else:
            out.append(Insight("ok", "O cartão cabe no que sobra",
                               f"faturas médias de {_br(v.card_average)}; sobra pelo menos {_br(low.free)}."))  # fmt: skip
    # alívios: o mês depois da última parcela de alguma compra
    reliefs = [(prev, m) for prev, m in pairwise(months) if prev.ending and prev.cards > m.cards]
    for prev, m in reliefs[:SHOWN]:
        more = len(prev.ending) - SHOWN
        names = ", ".join(prev.ending[:SHOWN]) + (f" e mais {more}" if more > 0 else "")
        title = f"Em {_label(m.month)} o cartão alivia {_br(prev.cards - m.cards)} por mês"
        out.append(Insight("info", title, names))
    extra = [m for m in months if m.extra > 0]
    if extra:
        detail = ", ".join(f"{_label(m.month)}: {_br(m.extra)}" for m in extra)
        out.append(Insight("ok", "Hora extra já confirmada", f"{detail} (horas já batidas)"))
    out.append(Insight("info", f"Ainda faltam {_br(v.owed)} das compras parceladas",
                       f"{len(v.parcels)} compra(s); a última parcela é em {_label(months[-1].month)}."))  # fmt: skip
    return out
