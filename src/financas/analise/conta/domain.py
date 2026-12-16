"""Conta corrente: o que sobra na conta depois de tirar o que outras telas já explicam.

Fica de fora (com o nome da tela que mostra): faturas (Cartões), salário (Salário), vendas e estoque do
Mercado Livre, cofrinhos e rendimentos (Patrimônio), despesas fixas pagas pela conta (Despesas fixas) e o
dinheiro da Revenda: o Pix que casa com uma venda ou um pedido registrado (mesma pessoa, mesmo valor, até 3
dias), mais o que você marcou como Revenda. Pix a fornecedor sem pedido registrado é compra sua: fica aqui. A
ajuda de custo da terapia (regra fixa) também sai: paga a terapia, não é comportamento. Transferências entre contas suas, Pix devolvido,
empréstimo, consórcio e o que você marcou "não contar" não são gasto nem renda: não aparecem.

O resto é o seu comportamento, por assunto (grupo da categoria). Sem média: cada mês é comparado com o mês
anterior no mesmo período (até o dia do último extrato, se o mês ainda não terminou).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

from financas.core.money import brl
from financas.core.months import shift
from financas.gastos.api import ENTRADA, OTHER_CARD, SAIDA, UNCATEGORIZED, Movement, Tag
from financas.revenda.api import SALE, ResalePayment

ZERO = Decimal(0)
CARDS, FIXED, RESALE, ML, SALARY, SAVINGS = (
    "Cartões",
    "Despesas fixas",
    "Revenda",
    "Mercado Livre",
    "Salário",
    "Patrimônio (cofrinhos)",
)
THERAPY_AID = "Ajuda de custo (terapia)"  # categoria: a ajuda fixa que paga a terapia
THERAPY = "Ajuda da terapia (paga a terapia)"
ML_STOCK = "Estoque Mercado Livre"  # categoria: a compra de estoque já sai na tela do Mercado Livre
SAVINGS_GROUP = "Investimentos"  # rendimentos dos cofrinhos
MATCH_DAYS = 3  # venda/pedido registrado x Pix: até 3 dias de diferença
MIN_CHANGE = Decimal(50)  # diferença menor que isso não vira frase em "O que mudou"
CHANGES = 3
PEOPLE_KINDS = ("PIX ENVIADO", "PIX RECEBIDO")  # Pix por QR code é loja; enviado/recebido é pessoa


def move_id(m: Movement) -> str:
    """Identifica um lançamento entre leituras do extrato (para a marcação "é da Revenda")."""
    return f"{m.entry.day.isoformat()}|{m.key}|{m.entry.amount}"


def is_pix(m: Movement) -> bool:
    return "PIX" in m.entry.kind.upper()


# (a tela que já mostra, regra) na ordem: a primeira que vale decide. "" = não é gasto nem renda.
# As marcas de outra tela vêm antes do "não contar": salário e fatura chegam como "não contar" na conta.
RULES: tuple[tuple[str, Callable[[Movement], bool]], ...] = (
    (CARDS, lambda m: m.tag in (Tag.CARD_BILL, Tag.OTHER_CARD) or m.category == OTHER_CARD),
    (SALARY, lambda m: m.tag is Tag.SALARY),
    (ML, lambda m: m.tag in (Tag.OWN_SALES, Tag.MARKETPLACE) or m.category == ML_STOCK),
    (SAVINGS, lambda m: m.tag is Tag.INVESTMENT or m.group == SAVINGS_GROUP),
    (THERAPY, lambda m: m.category == THERAPY_AID),
    ("", lambda m: not m.counted),
)


def elsewhere(m: Movement, fixed_keys: set[str]) -> str | None:
    """A tela que já mostra este lançamento; "" = não é gasto nem renda; None = fica na Conta corrente."""
    screen = next((name for name, rule in RULES if rule(m)), None)
    if screen is None and m.direction == SAIDA and m.key in fixed_keys:
        return FIXED
    return screen


def resale_ids(moves: Sequence[Movement], payments: Iterable[ResalePayment], marked: set[str]) -> set[str]:
    """Os lançamentos que são da Revenda: cada venda e cada pedido registrado casa com um Pix (mesma pessoa,
    mesmo valor, até 3 dias); mais o que você marcou. Pix a fornecedor sem pedido é compra sua: fica de fora."""
    found = {move_id(m) for m in moves if move_id(m) in marked}
    for p in sorted(payments, key=lambda p: p.day):
        direction = ENTRADA if p.kind == SALE else SAIDA
        options = [
            m
            for m in moves
            if m.direction == direction
            and move_id(m) not in found
            and m.value == p.amount
            and abs((m.entry.day - p.day).days) <= MATCH_DAYS
            and p.matches(m.name)
        ]
        if options:
            found.add(move_id(min(options, key=lambda m: abs((m.entry.day - p.day).days))))
    return found


ACCOUNT = "Conta corrente"  # fica nesta tela (o variável)


def buckets(moves: Sequence[Movement], fixed_keys: set[str], resale: set[str]) -> dict[str, str]:
    """move_id -> onde o lançamento aparece: uma das telas acima, ACCOUNT ou "" (não é gasto nem renda)."""
    out = {}
    for m in moves:
        where = elsewhere(m, fixed_keys)
        if where is None:
            where = RESALE if move_id(m) in resale else ACCOUNT
        out[move_id(m)] = where
    return out


@dataclass(frozen=True)
class Line:
    move: Movement
    id: str
    subject: str  # grupo da categoria (ou "Sem categoria")
    marked: bool = False  # você marcou como Revenda (dá para desfazer)

    @property
    def day(self) -> date:
        return self.move.entry.day

    @property
    def value(self) -> Decimal:
        return self.move.value


@dataclass
class Subject:
    name: str
    direction: str
    value: Decimal
    previous: Decimal | None  # mesmo período do mês anterior (None = não há mês anterior)
    lines: list[Line]


@dataclass
class Person:
    name: str
    key: str
    sent: Decimal
    received: Decimal
    lines: list[Line]


@dataclass(frozen=True)
class Change:
    tone: str  # warn | ok | info
    title: str
    detail: str
    subject: str = ""  # abre o assunto na tela
    direction: str = SAIDA
    value: Decimal = ZERO  # tamanho da mudança em reais (para ordenar com outras leituras)


@dataclass(frozen=True)
class Totals:
    went_out: Decimal
    came_in: Decimal
    pix_out: Decimal
    debits: Decimal  # saídas que não são Pix (débito automático, boleto, imposto...)


@dataclass
class MonthReport:
    month: str
    months: list[str]
    previous_month: str | None
    until: date | None  # mês ainda aberto: extrato vai até este dia (a comparação usa o mesmo período)
    totals: Totals
    before: Totals | None
    out_subjects: list[Subject]
    in_subjects: list[Subject]
    people: list[Person]
    changes: list[Change]
    uncategorized: list[Line]
    marked: list[Line]  # o que você marcou como Revenda neste mês
    elsewhere_out: dict[str, Decimal] = field(default_factory=dict)
    elsewhere_in: dict[str, Decimal] = field(default_factory=dict)


def _totals(lines: Sequence[Line]) -> Totals:
    out = [x for x in lines if x.move.direction == SAIDA]
    return Totals(
        sum((x.value for x in out), ZERO),
        sum((x.value for x in lines if x.move.direction == ENTRADA), ZERO),
        sum((x.value for x in out if is_pix(x.move)), ZERO),
        sum((x.value for x in out if not is_pix(x.move)), ZERO),
    )


def _subjects(lines: Sequence[Line], before: Sequence[Line] | None, direction: str) -> list[Subject]:
    now: dict[str, list[Line]] = defaultdict(list)
    for x in lines:
        if x.move.direction == direction:
            now[x.subject].append(x)
    prev: dict[str, Decimal] = defaultdict(Decimal)
    for x in before or ():
        if x.move.direction == direction:
            prev[x.subject] += x.value
    names = set(now) | (set(prev) if before is not None else set())
    out = [
        Subject(
            n,
            direction,
            sum((x.value for x in now.get(n, [])), ZERO),
            prev.get(n, ZERO) if before is not None else None,
            sorted(now.get(n, []), key=lambda x: x.day, reverse=True),
        )
        for n in names
    ]
    return sorted(out, key=lambda s: (-s.value, -(s.previous or ZERO), s.name))


def _people(lines: Sequence[Line]) -> list[Person]:
    by_key: dict[str, Person] = {}
    for x in lines:
        if x.move.entry.kind.upper() not in PEOPLE_KINDS:
            continue
        p = by_key.setdefault(x.move.key, Person(x.move.name, x.move.key, ZERO, ZERO, []))
        if x.move.direction == SAIDA:
            p.sent += x.value
        else:
            p.received += x.value
        p.lines.append(x)
    return sorted(by_key.values(), key=lambda p: -(p.sent + p.received))


def _changes(out_subjects: list[Subject], in_subjects: list[Subject], month_name: str) -> list[Change]:
    """Até 3 frases sobre o que mudou em relação ao mês anterior, das maiores diferenças para as menores."""
    found: list[tuple[Decimal, Change]] = []
    for s in out_subjects:
        if s.previous is None:
            continue
        diff = s.value - s.previous
        if abs(diff) < MIN_CHANGE:
            continue
        if s.previous == ZERO:
            change = Change(
                "info", f"{s.name} apareceu: {brl(s.value)}", f"Em {month_name} não saiu nada aqui.", s.name
            )
        elif s.value == ZERO:
            change = Change("ok", f"{s.name} sumiu", f"Em {month_name} tinham saído {brl(s.previous)}.", s.name)
        elif diff > 0:
            change = Change(
                "warn",
                f"{s.name}: {brl(diff)} a mais",
                f"{brl(s.value)} contra {brl(s.previous)} em {month_name}.",
                s.name,
            )
        else:
            change = Change(
                "ok",
                f"{s.name}: {brl(-diff)} a menos",
                f"{brl(s.value)} contra {brl(s.previous)} em {month_name}.",
                s.name,
            )
        found.append((abs(diff), change))
    for s in in_subjects:
        if s.previous is None:
            continue
        diff = s.value - s.previous
        if abs(diff) < MIN_CHANGE:
            continue
        word = "a mais" if diff > 0 else "a menos"
        found.append(
            (
                abs(diff),
                Change(
                    "ok" if diff > 0 else "info",
                    f"Entrou {brl(abs(diff))} {word} de {s.name}",
                    f"{brl(s.value)} contra {brl(s.previous)} em {month_name}.",
                    s.name,
                    ENTRADA,
                ),
            )
        )
    found.sort(key=lambda t: -t[0])
    return [replace(c, value=v) for v, c in found[:CHANGES]]


@dataclass(frozen=True)
class Sources:
    """O que vem de fora da conta para separar o que já é de outras telas."""

    fixed_keys: set[str]  # contrapartes das despesas fixas pagas pela conta
    payments: Sequence[ResalePayment]  # vendas e pedidos da Revenda
    marked: set[str]  # ids que você marcou como da Revenda
    statement_until: date | None  # último dia coberto pelos extratos


def build(
    moves: Sequence[Movement],
    months: list[str],
    month: str,
    sources: Sources,
    month_name: Callable[[str], str],
) -> MonthReport:
    """`moves`: a conta classificada. `months`: os meses da tela (desde o corte). `month_name("2026-11")`
    -> "novembro" (para as frases)."""
    fixed_keys, marked, statement_until = sources.fixed_keys, sources.marked, sources.statement_until
    resale = resale_ids(moves, sources.payments, marked)
    lines: list[Line] = []
    elsewhere_out: dict[str, Decimal] = defaultdict(Decimal)
    elsewhere_in: dict[str, Decimal] = defaultdict(Decimal)
    previous_month = shift(month, -1) if shift(month, -1) in months else None
    for m in moves:
        if m.month not in (month, previous_month):
            continue
        where = elsewhere(m, fixed_keys)
        mid = move_id(m)
        if where is None and mid in resale:
            where = RESALE
        if where is not None:
            if where and m.month == month:
                (elsewhere_out if m.direction == SAIDA else elsewhere_in)[where] += m.value
            continue
        lines.append(Line(m, mid, m.group or m.category or UNCATEGORIZED))
    lines_now = [x for x in lines if x.move.month == month]
    marked_now = [
        Line(m, move_id(m), m.group or m.category, True) for m in moves if m.month == month and move_id(m) in marked
    ]

    until = statement_until if statement_until and f"{statement_until:%Y-%m}" == month else None
    before = None
    if previous_month:
        before = [x for x in lines if x.move.month == previous_month and (until is None or x.day.day <= until.day)]
    out_subjects = _subjects(lines_now, before, SAIDA)
    in_subjects = _subjects(lines_now, before, ENTRADA)
    return MonthReport(
        month=month,
        months=months,
        previous_month=previous_month,
        until=until,
        totals=_totals(lines_now),
        before=_totals(before) if before is not None else None,
        out_subjects=out_subjects,
        in_subjects=in_subjects,
        people=_people(lines_now),
        changes=_changes(out_subjects, in_subjects, month_name(previous_month)) if previous_month else [],
        uncategorized=[x for x in lines_now if x.move.category == UNCATEGORIZED],
        marked=marked_now,
        elsewhere_out=dict(elsewhere_out),
        elsewhere_in=dict(elsewhere_in),
    )
