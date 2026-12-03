"""Mês atual: só o que é deste mês, contado pela data de hoje.

Cada lançamento do mês tem uma situação:
- confirmado: está no extrato da conta;
- estimado: a data já passou, mas o extrato ainda não chegou (conta como feito);
- previsto: a data ainda vai chegar;
- pelo menos: fatura que ainda não fechou (só as parcelas e assinaturas já conhecidas).

Fontes, sem projetar ritmo: o extrato (o que caiu e o que o banco anuncia), o salário (holerites e as
folhas pelo salário-base; banco de horas só com as horas já batidas), as despesas fixas pagas pela conta
e as faturas dos cartões que vencem no mês.

Saldo: o do começo do mês (pelo extrato) mais tudo o que entra e sai, dia a dia.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal

from financas.core.errors import AppError
from financas.gastos.api import IGNORE, Tag, fixed_expenses, load_account, load_cards
from financas.trabalho.api import salary_service_with

D = Decimal
ZERO = D(0)
ENTRADA, SAIDA = "entrada", "saida"
CONFIRMED, ESTIMATED, PLANNED, AT_LEAST = "confirmado", "estimado", "previsto", "pelo menos"
HAPPENED = (CONFIRMED, ESTIMATED)  # já aconteceu (de verdade ou pela data)
COMING = (PLANNED, AT_LEAST)
ACCOUNT = "Conta corrente"
DECEMBER = 12
LABELS = {"13": "13º salário", "banco_horas": "Hora extra (banco de horas)"}


@dataclass(frozen=True)
class Event:
    day: date
    direction: str  # ENTRADA | SAIDA
    label: str
    amount: Decimal  # sempre positivo
    kind: str  # salario | 13 | banco_horas | conta | conta_fixa | fatura
    status: str  # CONFIRMED | ESTIMATED | PLANNED | AT_LEAST
    detail: str = ""
    bill: bool = False  # conta a pagar do mês (despesa fixa ou fatura): entra na lista de contas

    @property
    def signed(self) -> Decimal:
        return self.amount if self.direction == ENTRADA else -self.amount


@dataclass(frozen=True)
class Insight:
    tone: str  # ok | warn | info
    title: str
    detail: str


@dataclass
class MonthView:
    today: date
    first: date
    last: date
    statement_until: date | None = None  # último dia coberto pelos extratos
    start_balance: Decimal | None = None  # saldo no começo do mês
    events: list[Event] = field(default_factory=list)  # só os do mês
    balance_by_day: list[tuple[date, Decimal]] = field(default_factory=list)  # saldo no fim de cada dia
    card_subscriptions: int = 0  # despesas fixas pagas no cartão (já dentro das faturas)
    insights: list[Insight] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def total(self, direction: str, statuses: tuple[str, ...]) -> Decimal:
        return sum((e.amount for e in self.events if e.direction == direction and e.status in statuses), ZERO)

    def balance_on(self, day: date) -> Decimal | None:
        return next((b for d, b in self.balance_by_day if d == day), None)


def _br(value: Decimal) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _ddmm(day: date) -> str:
    return f"{day:%d/%m}"


def _in_month(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _next_month(day: date) -> date:
    year, month = (day.year + 1, 1) if day.month == DECEMBER else (day.year, day.month + 1)
    return _in_month(year, month, day.day)


class _Builder:
    """Monta o mês em passos; `flows` guarda o que muda o saldo (inclusive o que não aparece na lista)."""

    def __init__(self, ctx, today: date) -> None:
        self.ctx = ctx
        first = today.replace(day=1)
        self.view = MonthView(today, first, _in_month(today.year, today.month, 31))
        self.flows: list[tuple[date, Decimal]] = []  # (dia, valor com sinal) para o saldo
        self.closing: Decimal | None = None  # saldo no fim do último extrato
        self.paid_cards: set[str] = set()
        self.weekly = {name: D(str(price)) for name, price in ctx.preferences().sessoes_semanais.items()} if ctx else {}
        self.confirmed_in_month = ZERO  # soma do que o extrato já mostra no mês
        self.confirmed_on: dict[date, Decimal] = {}  # o mesmo, dia a dia
        self.announced: list = []  # lançamentos futuros anunciados pelo banco

    # situação de algo que não está no extrato: pela data de hoje
    def _status(self, day: date) -> str:
        return ESTIMATED if day <= self.view.today else PLANNED

    def _covered(self, day: date) -> bool:
        """O extrato cobre o dia: o que caiu nele já está nos movimentos confirmados."""
        return self.view.statement_until is not None and day <= self.view.statement_until

    def add(self, event: Event) -> None:
        self.view.events.append(event)
        if event.status != CONFIRMED:
            self.flows.append((event.day, event.signed))

    def account(self) -> None:
        v = self.view
        loaded, account = load_account(self.ctx)
        v.warnings.extend(loaded.problems)
        if account is None:
            v.warnings.append("Sem extrato da conta: não dá para calcular o saldo.")
            return
        v.statement_until = account.last_day
        self.closing = max(loaded.statements, key=lambda s: s.end).closing
        # o que o extrato mostra depois do começo do mês muda o saldo, inclusive transferências suas
        month_moves = [m for m in account.moves if v.first <= m.entry.day <= v.last]
        self.confirmed_in_month = sum((m.entry.amount for m in month_moves), ZERO)
        for m in month_moves:
            self.confirmed_on[m.entry.day] = self.confirmed_on.get(m.entry.day, ZERO) + m.entry.amount
        for m in month_moves:
            if m.tag is Tag.CARD_BILL:
                self.paid_cards.add(m.card)
                v.events.append(
                    Event(m.entry.day, SAIDA, f"Fatura {m.card_name}", m.value, "fatura", CONFIRMED, bill=True)
                )
            elif m.category != IGNORE:
                v.events.append(Event(m.entry.day, m.direction, m.name, m.value, "conta", CONFIRMED, m.category))
        # anunciados pelo banco e ainda fora do extrato: os de antes do mês só entram no saldo inicial
        self.announced = [e for e in loaded.future if e.day <= v.last]
        for e in self.announced:
            event = Event(e.day, ENTRADA if e.amount > 0 else SAIDA, e.description.title(), abs(e.amount), "conta",
                          self._status(e.day), "anunciado pelo banco")  # fmt: skip
            if e.day >= v.first:
                self.add(event)
            else:
                self.flows.append((e.day, event.signed))

    def salary(self) -> None:
        v = self.view
        try:
            report = salary_service_with(self.ctx, bank_projection=False).report(v.first.year)
        except AppError as error:
            v.warnings.append(f"Salário fora da conta: {error.message}")
            return
        announced = {e.day for e in self.announced if e.amount > 0}
        for e in report.entries:
            if not v.first <= e.day <= v.last or e.net <= 0 or self._covered(e.day):
                continue
            if e.category.value == "salario" and e.day in announced:
                continue  # o banco já anunciou este pagamento: vale o valor dele
            label = LABELS.get(e.category.value, e.label)
            detail = e.label if e.category.value != "salario" else "pelo salário-base" if e.projected else "holerite"
            self.add(Event(e.day, ENTRADA, label, e.net, e.category.value, self._status(e.day), detail))

    def fixed(self) -> None:
        v = self.view
        try:
            report = fixed_expenses(self.ctx, v.today)
        except AppError as error:
            v.warnings.append(f"Despesas fixas fora da conta: {error.message}")
            return
        month = f"{v.first:%Y-%m}"
        index = report.months.index(month) if month in report.months else None
        for f in report.items:
            if f.hidden:
                continue
            if (f.origins[0] if f.origins else ACCOUNT) != ACCOUNT:
                v.card_subscriptions += 1  # vem dentro da fatura do cartão
                continue
            paid = f.history[index] if index is not None and index < len(f.history) else ZERO
            if paid > 0:  # já está no extrato deste mês: marca o lançamento como esta conta
                self._mark(f, lambda e, paid=paid: e.status == CONFIRMED and e.amount == paid, "pago")
                continue
            if self._mark(f, lambda e, f=f: e.status != CONFIRMED and self._same_bill(f, e), "agendado no banco"):
                continue  # o banco já tem o boleto agendado: vale a data e o valor dele
            day = _in_month(v.first.year, v.first.month, f.last_day.day)
            if self._covered(day):
                continue  # o extrato cobre o dia e ela não caiu: não houve cobrança
            amount, detail = f.monthly, f.category
            if len({x for x in f.history if x > 0}) > 1:
                detail = f"{f.category} · o valor muda: média dos últimos meses"
            price = self.weekly.get(f.name)
            if price:  # paga por sessão semanal: as sessões desde o último pagamento
                sessions = max(1, (day - f.last_day).days // 7)
                amount = price * sessions
                detail = (
                    f"estimativa: {sessions} sessões de {_br(D(price))} desde {_ddmm(f.last_day)}; "
                    "pode faltar sessão em alguma semana, o extrato confirma"
                )
            self.add(Event(day, SAIDA, f.name, amount, "conta_fixa", self._status(day), detail, bill=True))

    @staticmethod
    def _same_bill(f, e: Event) -> bool:
        """O lançamento é desta despesa fixa: o nome de quem recebe aparece nele, ou o valor bate (até 2%)."""
        keys = [pid.split(":", 1)[1] for pid, _name, _origin in f.payers if pid.startswith("conta:")]
        text = e.label.upper()
        return any(k and k.upper() in text for k in keys) or abs(e.amount - f.monthly) <= f.monthly * D("0.02")

    def _mark(self, f, matches, how: str) -> bool:
        """Transforma o lançamento da conta que é esta despesa fixa numa conta do mês (sem contar duas vezes)."""
        for i, e in enumerate(self.view.events):
            if e.direction == SAIDA and e.kind == "conta" and not e.bill and matches(e):
                detail = f"{how}: {e.label}" if how == "pago" else how
                self.view.events[i] = replace(e, label=f.name, kind="conta_fixa", detail=detail, bill=True)
                return True
        return False

    def cards(self) -> None:
        v = self.view
        by_card: dict[str, list] = {}
        for s in load_cards(self.ctx).statements:
            by_card.setdefault(s.card, []).append(s)
        for card, statements in by_card.items():
            if card in self.paid_cards:
                continue  # o pagamento já está no extrato
            last = max(statements, key=lambda s: s.due)
            due = [s for s in statements if v.first <= s.due <= v.last and not self._covered(s.due)]
            for s in due:
                self.add(Event(s.due, SAIDA, f"Fatura {s.bank}", s.total, "fatura", self._status(s.due),
                               "fatura fechada", bill=True))  # fmt: skip
            next_due = _next_month(last.due)
            if not due and v.first <= next_due <= v.last and not self._covered(next_due):
                known = last.next_installments or ZERO
                closes = f"fecha por volta de {_ddmm(_next_month(last.closing))}" if last.closing else "ainda aberta"
                self.add(Event(next_due, SAIDA, f"Fatura {last.bank}", known, "fatura", AT_LEAST,
                               f"{closes}; por enquanto só as parcelas", bill=True))  # fmt: skip

    def balance(self) -> None:
        v = self.view
        if self.closing is None or v.statement_until is None:
            return
        # saldo no começo do mês: o do fim do extrato, voltando o que ele já mostra do mês
        # e somando o que, de antes do mês, ainda não estava nele
        before = sum((x for d, x in self.flows if d < v.first), ZERO)
        v.start_balance = self.closing - self.confirmed_in_month + before
        balance = v.start_balance
        day = v.first
        while day <= v.last:
            balance += sum((x for d, x in self.flows if d == day), ZERO)
            if self._covered(day):  # o dia está no extrato: soma o que de fato caiu nele
                balance += self.confirmed_on.get(day, ZERO)
            v.balance_by_day.append((day, balance))
            day += timedelta(days=1)

    def insights(self) -> None:
        v = self.view
        out = v.insights
        if not v.balance_by_day:
            return
        ahead = [(d, b) for d, b in v.balance_by_day if d >= v.today]
        red = [d for d, b in ahead if b < 0]
        if red:
            worst_day, worst = min(ahead, key=lambda x: x[1])
            back = next((d for d, b in ahead if d > red[-1]), None)
            out.append(
                Insight(
                    "warn",
                    f"Conta negativa até {_ddmm(red[-1])}" if red[0] == v.today else f"Conta negativa de {_ddmm(red[0])} a {_ddmm(red[-1])}",
                    f"pior dia {_ddmm(worst_day)}: {_br(worst)}"
                    + (f"; volta ao positivo em {_ddmm(back)}" if back else "; não volta ao positivo neste mês"),
                )
            )  # fmt: skip
        bills_ahead = sorted((e for e in v.events if e.bill and e.status in COMING), key=lambda e: e.day)
        if bills_ahead:
            soon = [e for e in bills_ahead if e.day <= v.today + timedelta(days=7)]
            group = soon or bills_ahead[:2]
            total = sum((e.amount for e in group), ZERO)
            names = ", ".join(f"{e.label} ({_ddmm(e.day)})" for e in group)
            title = "Nos próximos 7 dias você paga" if soon else "Próximas contas"
            out.append(Insight("info", f"{title} {_br(total)}", names))
        income = sorted((e for e in v.events if e.direction == ENTRADA and e.status in COMING), key=lambda e: e.day)
        if income:
            e = income[0]
            out.append(Insight("ok", f"Próxima entrada: {_br(e.amount)} em {_ddmm(e.day)}", e.label))


def build(ctx, today: date) -> MonthView:
    b = _Builder(ctx, today)
    b.account()
    b.salary()
    b.fixed()
    b.cards()
    b.view.events.sort(key=lambda e: (e.day, e.direction != ENTRADA, -e.amount))
    b.balance()
    b.insights()
    return b.view
