"""Mês a mês: um mês de cada vez, contado pela data de hoje (o atual, os que já passaram e os próximos).

Mês que já passou ou o atual: o extrato mais o que se sabe, com o saldo dia a dia.
Mês que ainda vai chegar: só o que já está contratado (salário, despesas fixas e, no cartão, as parcelas
já compradas e as assinaturas); sem saldo, porque compras novas no cartão ainda não são conhecidas.

Cada lançamento do mês tem uma situação:
- confirmado: está no extrato da conta;
- estimado: a data já passou, mas o extrato ainda não chegou (conta como feito);
- previsto: a data ainda vai chegar;
- pelo menos: fatura que ainda não fechou (só as parcelas e assinaturas já conhecidas).

Fontes, sem projetar ritmo: o extrato (o que caiu e o que o banco anuncia), o salário (holerites e as
folhas pelo salário-base; banco de horas só com as horas já batidas), as vendas do Mercado Livre já
feitas (no dia em que o dinheiro libera), vendas e pedidos da Revenda ainda fora do extrato, as despesas fixas pagas pela conta e as faturas dos cartões
que vencem no mês.

Saldo: o do começo do mês (pelo extrato) mais tudo o que entra e sai, dia a dia.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from financas.analise.patrimonio.api import cash_now
from financas.core.errors import AppError
from financas.core.money import brl
from financas.core.months import START, clamp, month_start, same_day_next_month, span
from financas.core.payroll import payday
from financas.gastos.api import IGNORE, Tag, fixed_expenses, load_account, load_cards
from financas.mercado_livre.api import sale_releases
from financas.revenda.api import SALE, resale_payments
from financas.trabalho.api import bank_hours_service, salary_service_with

D = Decimal
ZERO = D(0)
ENTRADA, SAIDA = "entrada", "saida"
CONFIRMED, ESTIMATED, PLANNED, AT_LEAST = "confirmado", "estimado", "previsto", "pelo menos"
HAPPENED = (CONFIRMED, ESTIMATED)  # já aconteceu (de verdade ou pela data)
COMING = (PLANNED, AT_LEAST)
ACCOUNT = "Conta corrente"
LABELS = {"13": "13º salário", "banco_horas": "Hora extra (banco de horas)"}
FIRST_MONTH = START
SHOWN = 3  # nomes de compra mostrados num insight


@dataclass(frozen=True)
class Event:
    day: date
    direction: str  # ENTRADA | SAIDA
    label: str
    amount: Decimal  # sempre positivo
    kind: str  # salario | 13 | banco_horas | mercado_livre | revenda | conta | conta_fixa | fatura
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
    future: bool = False  # mês que ainda vai chegar: sem saldo, só o contratado
    insights: list[Insight] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def total(self, direction: str, statuses: tuple[str, ...]) -> Decimal:
        return sum((e.amount for e in self.events if e.direction == direction and e.status in statuses), ZERO)

    def balance_on(self, day: date) -> Decimal | None:
        return next((b for d, b in self.balance_by_day if d == day), None)


def _ddmm(day: date) -> str:
    return f"{day:%d/%m}"


class _Builder:
    """Monta o mês em passos; `flows` guarda o que muda o saldo (inclusive o que não aparece na lista)."""

    def __init__(self, ctx, today: date, first: date | None = None) -> None:
        self.ctx = ctx
        first = first or today.replace(day=1)
        self.view = MonthView(today, first, clamp(first.year, first.month, 31))
        self.view.future = first > today
        self.fixed_report = None  # despesas fixas e parcelas (lidas uma vez)
        self.confirmed_after = ZERO  # o que o extrato mostra depois do fim do mês (mês que já passou)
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
        self.confirmed_after = sum((m.entry.amount for m in account.moves if m.entry.day > v.last), ZERO)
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
        if v.future and not any(v.first <= e.day <= v.last for e in report.entries):
            self._salary_ahead()
            return
        for e in report.entries:
            if not v.first <= e.day <= v.last or e.net <= 0 or self._covered(e.day):
                continue
            if e.category.value == "salario" and e.day in announced:
                continue  # o banco já anunciou este pagamento: vale o valor dele
            label = LABELS.get(e.category.value, e.label)
            detail = e.label if e.category.value != "salario" else "pelo salário-base" if e.projected else "holerite"
            self.add(Event(e.day, ENTRADA, label, e.net, e.category.value, self._status(e.day), detail))

    def mercado_livre(self) -> None:
        """Vendas do Mercado Livre que liberam no mês e o extrato ainda não cobre: previstas no dia da liberação.

        Depois que o extrato cobre o dia, vale o extrato (o Pix seu das vendas, quando você transfere).
        """
        v = self.view
        try:
            releases = sale_releases(self.ctx)
        except AppError as error:
            v.warnings.append(f"Mercado Livre fora da conta: {error.message}")
            return
        for r in releases:
            if v.first <= r.day <= v.last and not self._covered(r.day):
                detail = f"{r.label} · venda de {_ddmm(r.sold_on)}, libera no Mercado Pago"
                self.add(Event(r.day, ENTRADA, "Mercado Livre", r.amount, "mercado_livre", self._status(r.day), detail))

    def revenda(self) -> None:
        """Vendas e pedidos da Revenda cadastrados depois do último extrato: o Pix do cliente entra e o do
        fornecedor sai no dia cadastrado. Depois que o extrato cobre o dia, vale o extrato."""
        v = self.view
        try:
            payments = resale_payments(self.ctx)
        except AppError as error:
            v.warnings.append(f"Revenda fora da conta: {error.message}")
            return
        for p in payments:
            if not v.first <= p.day <= v.last or self._covered(p.day) or p.amount <= 0:
                continue
            sale = p.kind == SALE
            label = f"Revenda: {p.who}" if sale else f"Revenda: pedido {p.who}"
            detail = "venda cadastrada, Pix do cliente" if sale else "pedido cadastrado, Pix ao fornecedor"
            direction = ENTRADA if sale else SAIDA
            self.add(Event(p.day, direction, label, p.amount, "revenda", self._status(p.day), detail))

    def _salary_ahead(self) -> None:
        """Mês sem holerite ainda (o ano que vem): adiantamento e folha pelo salário-base, mais a hora extra
        já batida que cai na folha deste mês."""
        v = self.view
        try:
            basis = salary_service_with(self.ctx, bank_projection=False).report(v.today.year).basis
        except AppError as error:
            v.warnings.append(f"Salário fora da conta: {error.message}")
            return
        if basis is None:
            return
        calendar = self.ctx.calendar
        advance = clamp(v.first.year, v.first.month, 15)
        while not calendar.is_business_day(advance):  # cai no dia útil anterior, como no holerite
            advance -= timedelta(days=1)
        folha = payday(v.first.year, v.first.month, calendar, self.ctx.settings.payroll.december_payday)
        self.add(Event(advance, ENTRADA, "Adiantamento", basis.advance, "salario", PLANNED, "pelo salário-base"))
        self.add(Event(folha, ENTRADA, "Folha", basis.folha_net(), "salario", PLANNED, "pelo salário-base"))
        try:
            payments = bank_hours_service(self.ctx, projection=False).report().payments
        except AppError as error:
            v.warnings.append(f"Banco de horas fora da conta: {error.message}")
            return
        for pay in payments:
            if v.first <= pay.pay_date <= v.last and pay.gross > 0:
                net = basis.folha_net(D(pay.gross)) - basis.folha_net()  # o que a hora extra soma, já sem IR/INSS
                self.add(Event(pay.pay_date, ENTRADA, LABELS["banco_horas"], net, "banco_horas", PLANNED,
                               "horas já batidas"))  # fmt: skip

    def fixed(self) -> None:
        v = self.view
        try:
            report = fixed_expenses(self.ctx, v.today)
        except AppError as error:
            v.warnings.append(f"Despesas fixas fora da conta: {error.message}")
            return
        self.fixed_report = report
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
            day = clamp(v.first.year, v.first.month, f.last_day.day)
            if self._covered(day):
                continue  # o extrato cobre o dia e ela não caiu: não houve cobrança
            amount, detail = self._amount(f, month)
            self.add(Event(day, SAIDA, f.name, amount, "conta_fixa", self._status(day), detail, bill=True))

    def _amount(self, f, month: str) -> tuple[Decimal, str]:
        """Quanto a despesa fixa cobra no mês: o valor que você informou, as sessões semanais ou o de sempre."""
        known = dict(f.known).get(month)
        if known:  # você já sabe o valor da cobrança: vale ele, até o extrato confirmar
            return known, "valor da cobrança que você informou; o extrato confirma"
        if getattr(f, "schedule", ()):  # paga por sessão semanal: o mesmo cálculo das Despesas fixas
            return self._sessions(f, month)
        if len({x for x in f.history if x > 0}) > 1:
            return f.monthly, f"{f.category} · o valor muda: média dos últimos meses"
        return f.monthly, f.category

    def _sessions(self, f, month: str) -> tuple[Decimal, str]:
        """Despesa paga por sessão semanal: as sessões do mês (no dia da semana delas) desde o Pix anterior."""
        price = self.weekly.get(f.name, ZERO)
        for due, sessions, value in f.schedule:
            if f"{due:%Y-%m}" == month:
                return value, f"{sessions} sessões de {brl(price)} desde o Pix anterior; o extrato confirma"
        return f.monthly, f.category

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
            next_due = same_day_next_month(last.due)
            if not due and v.first <= next_due <= v.last and not self._covered(next_due):
                known = last.next_installments or ZERO
                closes = (
                    f"fecha por volta de {_ddmm(same_day_next_month(last.closing))}" if last.closing else "ainda aberta"
                )
                self.add(Event(next_due, SAIDA, f"Fatura {last.bank}", known, "fatura", AT_LEAST,
                               f"{closes}; por enquanto só as parcelas", bill=True))  # fmt: skip

    def cards_ahead(self) -> None:
        """Mês que ainda vai chegar: cada fatura no dia de vencimento, com as parcelas já compradas e as
        assinaturas daquele cartão. Compras novas ainda não são conhecidas: é "pelo menos"."""
        v, report = self.view, self.fixed_report
        if report is None:
            return
        key = f"{v.first:%Y-%m}"
        open_bills = cash_now(self.ctx, v.today).open_bills
        last: dict[str, date] = {}
        for s in load_cards(self.ctx).statements:
            last[s.bank] = max(last.get(s.bank, s.due), s.due)
        for bank, due in sorted(last.items()):
            origin = f"Cartão {bank}"
            parcels = [p for p in report.parcels if p.origin == origin and p.ends >= key]
            subs = [f for f in report.items if not f.hidden and f.origins and f.origins[0] == origin]
            amount = sum((p.amount for p in parcels), ZERO) + sum((f.monthly for f in subs), ZERO)
            opened = next((b for b in open_bills if b.bank == bank and f"{b.due:%Y-%m}" == key), None)
            paid_ahead = opened is not None and opened.certain < amount
            if opened is not None:  # a fatura aberta agora: o mesmo valor do Início e do Plano
                amount = opened.certain
            if not amount:
                continue
            parts = ([f"{len(parcels)} parcela(s) já comprada(s)"] if parcels else []) + (
                [f"{len(subs)} assinatura(s)"] if subs else []
            )
            if paid_ahead:
                parts = ["só o que ainda cai até fechar (o resto você já pagou)"]
            ending = [p.name for p in parcels if p.ends == key]
            detail = " + ".join(parts) + "; compras novas ainda não entram"
            if ending:
                detail += f". Última parcela: {', '.join(ending)}"
            day = clamp(v.first.year, v.first.month, due.day)
            self.add(Event(day, SAIDA, f"Fatura {bank}", amount, "fatura", AT_LEAST, detail, bill=True))

    def insights_ahead(self) -> None:
        """Mês que ainda vai chegar: só o que já se sabe (parcelas que acabam, primeira entrada)."""
        v = self.view
        report = self.fixed_report
        if report is not None:
            key = f"{v.first:%Y-%m}"
            ending = [p for p in report.parcels if p.ends == key]
            if ending:
                relief = sum((p.amount for p in ending), ZERO)
                names = ", ".join(p.name for p in ending[:SHOWN]) + (
                    f" e mais {len(ending) - SHOWN}" if len(ending) > SHOWN else ""
                )
                v.insights.append(Insight("info", f"Última parcela de {len(ending)} compra(s): o cartão alivia "
                                                  f"{brl(relief)} no mês seguinte", names))  # fmt: skip
        income_events = [e for e in v.events if e.direction == ENTRADA]
        if income_events:
            first = min(income_events, key=lambda e: e.day)
            v.insights.append(
                Insight("ok", f"Primeira entrada: {brl(first.amount)} em {_ddmm(first.day)}", first.label)
            )

    def balance(self) -> None:
        v = self.view
        if self.closing is None or v.statement_until is None:
            return
        # saldo no começo do mês: o do fim do extrato, voltando o que ele já mostra do mês
        # e somando o que, de antes do mês, ainda não estava nele
        before = sum((x for d, x in self.flows if d < v.first), ZERO)
        v.start_balance = self.closing - self.confirmed_in_month - self.confirmed_after + before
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
            rescue = (-worst).quantize(D("1"), rounding=ROUND_CEILING)  # em reais inteiros, para cima
            when = "hoje" if red[0] == v.today else f"até {_ddmm(red[0])}"
            detail = (
                f"sem o resgate, a conta fica negativa de {_ddmm(red[0])} a {_ddmm(red[-1])} "
                f"(o pior dia é {_ddmm(worst_day)})"
            )
            detail += (
                f"; a partir de {_ddmm(back)} dá para devolver ao cofrinho" if back else "; o mês não fecha positivo"
            )
            out.append(Insight("warn", f"Resgate {brl(rescue)} do cofrinho {when}", detail))
        bills_ahead = sorted((e for e in v.events if e.bill and e.status in COMING), key=lambda e: e.day)
        if bills_ahead:
            soon = [e for e in bills_ahead if e.day <= v.today + timedelta(days=7)]
            group = soon or bills_ahead[:2]
            total = sum((e.amount for e in group), ZERO)
            names = ", ".join(f"{e.label} ({_ddmm(e.day)})" for e in group)
            title = "Nos próximos 7 dias você paga" if soon else "Próximas contas"
            out.append(Insight("info", f"{title} {brl(total)}", names))
        income = sorted((e for e in v.events if e.direction == ENTRADA and e.status in COMING), key=lambda e: e.day)
        if income:
            e = income[0]
            out.append(Insight("ok", f"Próxima entrada: {brl(e.amount)} em {_ddmm(e.day)}", e.label))


MONTHS_AHEAD = 5  # sem parcela, ainda dá para ver os próximos meses


def months(ctx, today: date) -> list[str]:
    """Meses que dá para ver: de dezembro de 2026 (quando o sistema começou) até a última parcela já comprada,
    e pelo menos os próximos meses (salário e contas fixas já se sabe, mesmo sem parcela nenhuma)."""
    current = f"{today:%Y-%m}"
    last = f"{month_start(today, MONTHS_AHEAD):%Y-%m}"
    try:
        parcels = fixed_expenses(ctx, today).parcels
        last = max([last, *(p.ends for p in parcels)])
    except AppError:
        pass
    return span(min(FIRST_MONTH, current), last)


def build(ctx, today: date, month: date | None = None) -> MonthView:
    """O mês pedido (o de hoje, se nenhum): já passou ou é o atual = com saldo; ainda vai chegar = só o contratado."""
    b = _Builder(ctx, today, month.replace(day=1) if month else None)
    b.account()
    b.salary()
    b.mercado_livre()
    b.revenda()
    b.fixed()
    if b.view.future:
        b.cards_ahead()
    else:
        b.cards()
    b.view.events.sort(key=lambda e: (e.day, e.direction != ENTRADA, -e.amount))
    if b.view.future:
        b.insights_ahead()
    else:
        b.balance()
        b.insights()
    return b.view
