"""FGTS: depósitos de 8% lidos dos holerites, rendimento observado e saldo previsto.

O saldo real só a Caixa sabe; aqui ele vem do valor que você informa. A partir dele:
- rendimento = saldo informado - depósitos que já deviam estar na conta naquela data;
- taxa efetiva = a taxa mensal que transforma esses depósitos exatamente no saldo informado
  (junta JAM de 3% a.a., TR e distribuição de lucros);
- saldo previsto = saldo informado + depósitos seguintes + essa taxa, creditada todo dia 10.
"""

from __future__ import annotations

from calendar import DECEMBER, NOVEMBER
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from financas.core.payroll import BusinessCalendar
from financas.trabalho.holerites.api import Payslip, PayslipKind
from financas.trabalho.salario.api import BANK_PREFIXES, BankPayment, Basis, sum_lines, thirteenth_plan

D = Decimal
RATE = D("0.08")
JAM_MONTHLY = D("1.03") ** (D(1) / 12) - 1  # 3% a.a., sem TR: usado só sem saldo informado


@dataclass(frozen=True)
class Deposit:
    competence: str  # "AAAA-MM"
    due: date  # vence dia 20 do mês seguinte (ou dia útil anterior)
    parts: tuple[tuple[str, Decimal], ...]  # (categoria, valor): salario, banco_horas, 13
    projected: bool = False

    @property
    def amount(self) -> Decimal:
        return sum((v for _, v in self.parts), D(0))


@dataclass(frozen=True)
class InformedBalance:
    day: date
    balance: Decimal


@dataclass
class FgtsReport:
    today: date
    year: int
    deposits: list[Deposit]
    informed: list[InformedBalance]
    anchor: InformedBalance | None
    deposited_until_anchor: Decimal
    monthly_rate: Decimal | None
    estimate_today: Decimal
    estimate_year_end: Decimal
    pending_after_year: Decimal  # depósitos do ano que só caem em janeiro
    regular_deposit: Decimal | None  # 8% do salário-base
    warnings: list[str] = field(default_factory=list)


def cents(value: Decimal) -> Decimal:
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def due_date(competence: str, calendar: BusinessCalendar) -> date:
    year, month = (int(x) for x in competence.split("-"))
    year, month = (year + 1, 1) if month == DECEMBER else (year, month + 1)
    day = date(year, month, 20)
    while not calendar.is_business_day(day):
        day -= timedelta(days=1)
    return day


def actual_deposits(docs: Sequence[Payslip], calendar: BusinessCalendar) -> list[Deposit]:
    """Um depósito por competência, somando folha e 13º daquele mês."""
    by_month: dict[str, dict[str, Decimal]] = {}
    for p in docs:
        if not p.fgts:
            continue
        parts = by_month.setdefault(p.competence, {})
        if p.kind is PayslipKind.DECIMO_TERCEIRO:
            parts["13"] = parts.get("13", D(0)) + p.fgts
            continue
        bank = min(cents(sum_lines(p.lines, "earning", prefixes=BANK_PREFIXES) * RATE), p.fgts)
        parts["salario"] = parts.get("salario", D(0)) + p.fgts - bank
        if bank:
            parts["banco_horas"] = parts.get("banco_horas", D(0)) + bank
    return [
        Deposit(c, due_date(c, calendar), tuple((k, v) for k, v in parts.items() if v))
        for c, parts in sorted(by_month.items())
    ]


def projected_deposits(
    docs: Sequence[Payslip],
    actual: Sequence[Deposit],
    basis: Basis,
    year: int,
    calendar: BusinessCalendar,
    bank_payments: Sequence[BankPayment] = (),
) -> list[Deposit]:
    """Competências do ano depois do último holerite com FGTS, até dezembro."""
    last = max((d.competence for d in actual if d.competence.startswith(f"{year}-")), default=f"{year}-00")
    in_year = [p for p in docs if p.competence.startswith(f"{year}-")]
    plan = thirteenth_plan(in_year, basis)
    deposits = []
    for month in range(int(last[5:]) + 1, 13):
        competence = f"{year}-{month:02d}"
        bank = sum((p.gross for p in bank_payments if (p.pay_date.year, p.pay_date.month) == (year, month)), D(0))
        parts = [("salario", cents(basis.salary * RATE))]
        if bank > 0:
            parts.append(("banco_horas", cents(bank * RATE)))
        if month == NOVEMBER and plan.first is None:
            parts.append(("13", cents(plan.first_value * RATE)))
        if month == DECEMBER and not plan.second_paid:
            first_base = plan.first.fgts_base if plan.first and plan.first.fgts_base else plan.first_value
            parts.append(("13", cents((plan.full - first_base) * RATE)))
        deposits.append(Deposit(competence, due_date(competence, calendar), tuple(parts), projected=True))
    return deposits


def grow(balance: Decimal, start: date, end: date, deposits: Sequence[Deposit], monthly_rate: Decimal) -> Decimal:
    """Leva o saldo de `start` a `end`: rendimento todo dia 10 e depósitos no vencimento."""
    events: list[tuple[date, int, Decimal]] = [(d.due, 1, d.amount) for d in deposits if start < d.due <= end]
    month = date(start.year, start.month, 10)
    while month <= end:
        if month > start:
            events.append((month, 0, D(0)))  # crédito de juros antes de depósitos do mesmo dia
        month = date(month.year + (month.month == DECEMBER), month.month % DECEMBER + 1, 10)
    for _, kind, amount in sorted(events):
        balance = balance + amount if kind else balance * (1 + monthly_rate)
    return balance


def effective_rate(deposits: Sequence[Deposit], anchor: InformedBalance) -> Decimal | None:
    """Taxa mensal que leva os depósitos até o saldo informado (None se o saldo for menor que os depósitos)."""
    included = [d for d in deposits if d.due <= anchor.day]
    if not included:
        return None
    start = min(d.due for d in included) - timedelta(days=1)
    simulate = lambda r: grow(D(0), start, anchor.day, included, r)  # noqa: E731
    if simulate(D(0)) > anchor.balance:
        return None
    low, high = D(0), D("0.02")
    if simulate(high) < anchor.balance:
        return high
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (mid, high) if simulate(mid) < anchor.balance else (low, mid)
    return (low + high) / 2


def annual(monthly: Decimal) -> Decimal:
    return (1 + monthly) ** 12 - 1


def build_report(
    docs: Sequence[Payslip],
    informed: Sequence[InformedBalance],
    basis: Basis | None,
    today: date,
    calendar: BusinessCalendar,
    bank_payments: Sequence[BankPayment] = (),
) -> FgtsReport:
    year = today.year
    actual = actual_deposits(docs, calendar)
    projected = projected_deposits(docs, actual, basis, year, calendar, bank_payments) if basis else []
    deposits = [*actual, *projected]
    anchor = max(informed, key=lambda b: b.day) if informed else None
    warnings: list[str] = []
    year_end = date(year, 12, 31)

    if anchor:
        rate = effective_rate(deposits, anchor)
        if rate is None:
            warnings.append(
                "O saldo informado é menor que a soma dos depósitos dos holerites. Houve saque (aniversário, "
                "moradia)? A previsão usa só 3% a.a. a partir do saldo informado."
            )
        used = rate if rate is not None else JAM_MONTHLY
        today_value = grow(anchor.balance, anchor.day, today, deposits, used) if today >= anchor.day else anchor.balance
        year_end_value = grow(anchor.balance, anchor.day, year_end, deposits, used)
        until_anchor = sum((d.amount for d in deposits if d.due <= anchor.day), D(0))
    else:
        rate = None
        start = min((d.due for d in deposits), default=today) - timedelta(days=1)
        today_value = grow(D(0), start, today, deposits, JAM_MONTHLY)
        year_end_value = grow(D(0), start, year_end, deposits, JAM_MONTHLY)
        until_anchor = D(0)
        warnings.append(
            "Informe o saldo do app FGTS para a conta usar o rendimento real; por enquanto é estimado a 3% a.a."
        )

    pending = sum((d.amount for d in deposits if d.competence.startswith(f"{year}-") and d.due > year_end), D(0))
    return FgtsReport(
        today=today,
        year=year,
        deposits=deposits,
        informed=sorted(informed, key=lambda b: b.day),
        anchor=anchor,
        deposited_until_anchor=until_anchor,
        monthly_rate=rate,
        estimate_today=cents(today_value),
        estimate_year_end=cents(year_end_value),
        pending_after_year=cents(pending),
        regular_deposit=cents(basis.salary * RATE) if basis else None,
        warnings=warnings,
    )
