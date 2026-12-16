"""Férias: quando dá para tirar e quanto cai na conta tirando 30 dias ou vendendo 10.

Função pura sobre holerites já lidos. O cálculo segue o recibo de férias da empresa:
- férias = salário / 30 x dias de descanso; médias = média mensal das variáveis / 30 x dias;
- 1/3 sobre (férias + médias);
- abono (dias vendidos) = (salário + médias) / 30 x dias vendidos, mais 1/3. Abono não tem INSS nem IR;
- INSS e IR só sobre férias + médias + 1/3 (o IR das férias é calculado à parte da folha);
- média das variáveis: as do período aquisitivo (12 competências a partir do início dele), com as horas
  valorizadas pelo salário de hoje e o DSR pelo valor pago, dividida por 12;
O INSS das férias é o da última folha: vale para quem está no teto, que é o caso deste cadastro.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from financas.core.payroll import BusinessCalendar
from financas.trabalho.holerites.api import Payslip, PayslipKind
from financas.trabalho.salario.api import Basis, irrf

D = Decimal
ZERO = D(0)
FULL = 30
SELL_DAYS = 10
SELL_REQUEST_DAYS = 15  # o abono é pedido até 15 dias antes do fim do período aquisitivo (CLT 143)
MIN_PAY_ADVANCE = 2  # o recibo é pago até 2 dias antes do início (CLT 145)
_VARIABLE = ("BANCO DE HORAS", "DESCANSO SEMANAL", "ADIC NOTURNO", "DSR PARA ADIC", "HORA EXTRA", "HORAS EXTRAS")
_PCT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")


def cents(value: Decimal) -> Decimal:
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class AverageItem:
    competence: str  # "AAAA-MM" em que foi (ou será) pago
    value: Decimal  # valor que entra na média
    projected: bool  # True: horas já no banco, pagamento ainda não saiu


@dataclass(frozen=True)
class Line:
    label: str
    earning: Decimal = ZERO
    deduction: Decimal = ZERO


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    days_off: int
    sold_days: int
    lines: tuple[Line, ...]
    gross: Decimal  # tudo o que o recibo paga, antes dos descontos
    deductions: Decimal  # INSS + IR
    net: Decimal  # o que cai na conta, antes do início das férias
    leave_start: date
    leave_end: date
    return_day: date
    pay_day: date
    latest_start: date  # último início que ainda termina dentro do prazo


@dataclass(frozen=True)
class LastVacation:
    paid_on: date | None
    net: Decimal
    leave_start: date | None
    leave_end: date | None
    days_off: int
    sold_days: int


@dataclass
class VacationPlan:
    today: date
    accrual_start: date
    accrual_end: date
    earliest: date  # primeiro dia em que dá para começar
    deadline: date  # as férias precisam terminar até aqui
    sell_request_until: date
    allowed_starts: list[date]
    start: date
    salary: Decimal
    averages: Decimal  # média mensal das variáveis
    average_items: list[AverageItem]
    pay_advance_days: int
    scenarios: list[Scenario]
    last: LastVacation | None
    warnings: list[str] = field(default_factory=list)


def add_year(day: date) -> date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:  # 29/02
        return day.replace(year=day.year + 1, day=28)


def competences(start: date, months: int = 12) -> list[str]:
    return [f"{start.year + (start.month - 1 + i) // 12}-{(start.month - 1 + i) % 12 + 1:02d}" for i in range(months)]


def variable_value(p: Payslip, hourly: Decimal) -> Decimal:
    """Variáveis da folha para a média: horas pelo salário de hoje, DSR pelo valor pago."""
    total = ZERO
    for line in p.lines:
        desc = line.description.upper()
        if not desc.startswith(_VARIABLE):
            continue
        pct = _PCT.search(desc)
        if desc.startswith(("DESCANSO", "DSR")) or not pct or not line.reference:
            total += line.earning
            continue
        rate = D(pct.group(1).replace(",", ".")) / 100
        total += line.reference * hourly * (rate if desc.startswith("ADIC") else 1 + rate)
    return total


def average_items(
    docs: Sequence[Payslip], window: Sequence[str], hourly: Decimal, bank: Sequence[tuple[str, Decimal]]
) -> list[AverageItem]:
    """Variáveis do período aquisitivo: as das folhas e, depois da última folha, as do banco de horas."""
    folhas = [p for p in docs if p.kind is PayslipKind.FOLHA and p.competence in window]
    items = [AverageItem(p.competence, value, False) for p in folhas if (value := variable_value(p, hourly)) > 0]
    last = max((p.competence for p in docs if p.kind is PayslipKind.FOLHA), default="")
    items += [AverageItem(c, gross, True) for c, gross in bank if c in window and c > last and gross > 0]
    return sorted(items, key=lambda i: i.competence)


def can_start(day: date, calendar: BusinessCalendar) -> bool:
    """Férias não começam nos 2 dias antes de folga ou feriado: o início e os 2 dias seguintes são úteis."""
    return all(calendar.is_business_day(day + timedelta(days=i)) for i in range(3))


def allowed_starts(first: date, last: date, calendar: BusinessCalendar) -> list[date]:
    days = (last - first).days + 1
    return [d for i in range(max(days, 0)) if can_start(d := first + timedelta(days=i), calendar)]


def _previous_business_day(day: date, calendar: BusinessCalendar) -> date:
    while not calendar.is_business_day(day):
        day -= timedelta(days=1)
    return day


def _next_business_day(day: date, calendar: BusinessCalendar) -> date:
    while not calendar.is_business_day(day):
        day += timedelta(days=1)
    return day


@dataclass(frozen=True)
class Terms:
    """O que vale para os dois cenários: base de salário, média, data de início e prazos."""

    basis: Basis
    averages: Decimal
    start: date
    deadline: date
    pay_advance: int
    calendar: BusinessCalendar


def scenario(sid: str, title: str, days_off: int, sold: int, terms: Terms) -> Scenario:
    basis, averages, start, calendar = terms.basis, terms.averages, terms.start, terms.calendar
    year = start.year
    vacation = cents(basis.salary / FULL * days_off)
    avg = cents(averages / FULL * days_off)
    third = cents((vacation + avg) / 3)
    abono = cents((basis.salary + averages) / FULL * sold)
    abono_third = cents(abono / 3)
    taxable = vacation + avg + third
    inss = min(basis.inss, taxable)
    tax = irrf(taxable, inss, year)
    lines = [
        Line(f"Férias ({days_off} dias)", vacation),
        Line(f"Médias de horas extras ({days_off} dias)", avg),
        Line("1/3 de férias", third),
    ]
    if sold:
        lines += [Line(f"Abono: {sold} dias vendidos", abono), Line("1/3 do abono", abono_third)]
    lines += [Line("INSS", deduction=inss), Line("IR das férias", deduction=tax)]
    gross = taxable + abono + abono_third
    end = start + timedelta(days=days_off - 1)
    return Scenario(
        id=sid,
        title=title,
        days_off=days_off,
        sold_days=sold,
        lines=tuple(lines),
        gross=gross,
        deductions=inss + tax,
        net=gross - inss - tax,
        leave_start=start,
        leave_end=end,
        return_day=_next_business_day(end + timedelta(days=1), calendar),
        pay_day=_previous_business_day(start - timedelta(days=terms.pay_advance), calendar),
        latest_start=terms.deadline - timedelta(days=days_off - 1),
    )


def _used_days(p: Payslip) -> int:
    return int(p.reference("FERIAS") + p.reference("ABONO DE FERIAS"))


def build_plan(  # noqa: PLR0913 - as peças vêm prontas do serviço
    docs: Sequence[Payslip],
    basis: Basis,
    bank: Sequence[tuple[str, Decimal]],
    calendar: BusinessCalendar,
    today: date,
    hours_divisor: int = 200,
    start: date | None = None,
) -> VacationPlan | None:
    """None quando não há recibo de férias: sem ele não dá para saber o período aquisitivo."""
    receipts = sorted(
        ((p.vacation.accrual_end, p.vacation, p) for p in docs if p.vacation and p.vacation.accrual_end),
        key=lambda r: r[0],
    )
    if not receipts:
        return None
    last_end, info, latest = receipts[-1]
    warnings: list[str] = []
    used = sum(_used_days(p) for end, _, p in receipts if end == last_end)
    if 0 < used < FULL:
        warnings.append(
            f"Do período que terminou em {last_end:%d/%m/%Y} ainda restam {FULL - used} dias. "
            "Esta tela mostra as férias do período seguinte."
        )

    accrual_start = last_end + timedelta(days=1)
    accrual_end = add_year(last_end)
    earliest = accrual_end + timedelta(days=1)
    deadline = add_year(accrual_end)
    starts = allowed_starts(max(earliest, today + timedelta(days=1)), deadline - timedelta(days=FULL - 1), calendar)
    chosen = start if start in starts else next((d for d in starts if start and d >= start), None)
    if start and chosen != start:
        warnings.append(
            f"As férias não podem começar em {start:%d/%m/%Y}: o início precisa ser um dia útil seguido de "
            "mais dois dias úteis (não pode ser quinta, sexta nem véspera de feriado)."
        )
    chosen = chosen or (starts[0] if starts else earliest)

    hourly = basis.salary / hours_divisor
    items = average_items(docs, competences(accrual_start), hourly, bank)
    averages = cents(sum((i.value for i in items), ZERO) / 12)
    pay_advance = MIN_PAY_ADVANCE
    if latest.paid_on and info.leave_start:
        pay_advance = max(MIN_PAY_ADVANCE, (info.leave_start - latest.paid_on).days)
    terms = Terms(basis, averages, chosen, deadline, pay_advance, calendar)
    scenarios = [
        scenario("vender", f"Tirar {FULL - SELL_DAYS} e vender {SELL_DAYS}", FULL - SELL_DAYS, SELL_DAYS, terms),
        scenario("trinta", f"Tirar os {FULL} dias", FULL, 0, terms),
    ]
    last = LastVacation(
        paid_on=latest.paid_on,
        net=latest.net,
        leave_start=info.leave_start,
        leave_end=info.leave_end,
        days_off=int(latest.reference("FERIAS")),
        sold_days=int(latest.reference("ABONO DE FERIAS")),
    )
    return VacationPlan(
        today=today,
        accrual_start=accrual_start,
        accrual_end=accrual_end,
        earliest=earliest,
        deadline=deadline,
        sell_request_until=accrual_end - timedelta(days=SELL_REQUEST_DAYS),
        allowed_starts=starts,
        start=chosen,
        salary=basis.salary,
        averages=averages,
        average_items=items,
        pay_advance_days=pay_advance,
        scenarios=scenarios,
        last=last,
        warnings=warnings,
    )
