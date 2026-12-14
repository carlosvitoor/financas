"""Regras do painel de salário: o que entrou (holerites) e o que deve entrar até o fim do ano.

Tudo aqui é função pura sobre holerites já lidos, para ser testado sem PDFs.
"""

from __future__ import annotations

import statistics
import unicodedata
from calendar import NOVEMBER
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

from financas.core.errors import MissingDataError
from financas.core.money import brl_number
from financas.core.payroll import BusinessCalendar, payday
from financas.trabalho.holerites.api import Payslip, PayslipKind
from financas.trabalho.salario.irrf import irrf

D = Decimal
ZERO = Decimal(0)
VARIABLE_PREFIXES = (
    "BANCO DE HORAS",
    "DESCANSO SEMANAL",
    "ADIC NOTURNO",
    "DSR PARA ADIC",
    "HORA EXTRA",
    "HORAS EXTRAS",
)
BANK_PREFIXES = ("BANCO DE HORAS", "DESCANSO SEMANAL")


ADVANCE, PAYROLL = "Adiantamento", "Folha"  # rótulos dos dois pagamentos de salário do mês


class Category(str, Enum):
    SALARIO = "salario"
    BANCO = "banco_horas"
    DECIMO = "13"
    FERIAS = "ferias"
    PLR = "plr"
    OUTROS = "outros"


@dataclass(frozen=True)
class Entry:
    day: date  # quando cai na conta
    category: Category
    label: str
    net: Decimal
    projected: bool
    detail: str = ""


@dataclass(frozen=True)
class BankPayment:
    """Pagamento do banco de horas vindo do módulo Banco de horas (bruto, já com DSR)."""

    pay_date: date
    gross: Decimal
    label: str


@dataclass(frozen=True)
class Basis:
    """Parâmetros tirados dos holerites mais recentes para projetar os próximos meses."""

    salary: Decimal
    inss: Decimal
    advance_ratio: Decimal
    other_deductions: Decimal
    year: int

    def folha_net(self, extra_gross: Decimal = ZERO) -> Decimal:
        gross = self.salary + extra_gross
        tax = irrf(gross, self.inss, self.year)
        return cents(gross - self.inss - tax - self.advance - self.other_deductions)

    @property
    def advance(self) -> Decimal:
        return cents(self.salary * self.advance_ratio)


@dataclass
class Vacation:
    paid_on: date | None = None
    net: Decimal = ZERO
    leave_start: date | None = None
    leave_end: date | None = None
    next_right: date | None = None  # quando completa o próximo período aquisitivo
    deadline: date | None = None  # limite para tirar essas próximas férias


@dataclass
class SalaryReport:
    year: int
    today: date
    entries: list[Entry]
    basis: Basis | None
    salary_changes: list[tuple[str, Decimal]]
    taxes: dict[str, Decimal]
    vacation: Vacation
    thirteenth_note: str = ""
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def cents(value: Decimal) -> Decimal:
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()


def sum_lines(lines: Iterable, attr: str, *, contains: Sequence[str] = (), prefixes: Sequence[str] = ()) -> Decimal:
    total = D(0)
    for line in lines:
        desc = _plain(line.description)
        if (contains and any(c in desc for c in contains)) or (prefixes and desc.startswith(tuple(prefixes))):
            total += getattr(line, attr)
    return total


def _inss(p: Payslip) -> Decimal:
    return sum_lines(p.lines, "deduction", contains=("INSS", "I.N.S.S"))


def _irrf(p: Payslip) -> Decimal:
    return sum_lines(p.lines, "deduction", contains=("IRRF", "I.R.R.F"))


def _month(competence: str) -> tuple[int, int]:
    year, month = competence.split("-")
    return int(year), int(month)


def _previous_business_day(day: date, calendar: BusinessCalendar) -> date:
    while not calendar.is_business_day(day):
        day -= timedelta(days=1)
    return day


def cash_day(p: Payslip, calendar: BusinessCalendar, december_payday: int = 30) -> date:
    """Dia em que o recibo caiu na conta. A folha vale no mês da competência
    (a folha do mês de férias às vezes sai com a data do recibo de férias)."""
    if p.kind is PayslipKind.FOLHA:
        year, month = _month(p.competence)
        if p.paid_on is None or (p.paid_on.year, p.paid_on.month) != (year, month):
            return payday(year, month, calendar, december_payday)
    if p.paid_on:
        return p.paid_on
    year, month = _month(p.competence)
    return payday(year, month, calendar, december_payday)


# -- o que já entrou ----------------------------------------------------------------------


def actual_entries(docs: Sequence[Payslip], calendar: BusinessCalendar, december_payday: int = 30) -> list[Entry]:
    entries: list[Entry] = []
    for p in docs:
        day = cash_day(p, calendar, december_payday)
        if p.kind is PayslipKind.ADIANTAMENTO:
            entries.append(Entry(day, Category.SALARIO, ADVANCE, p.net, False))
        elif p.kind is PayslipKind.FOLHA:
            bank_gross = sum_lines(p.lines, "earning", prefixes=BANK_PREFIXES)
            rate = (p.ir_bracket_pct or D("27.5")) / 100
            bank_net = min(cents(bank_gross * (1 - rate)), max(p.net, D(0)))
            entries.append(Entry(day, Category.SALARIO, PAYROLL, p.net - bank_net, False))
            if bank_net > 0:
                entries.append(
                    Entry(
                        day,
                        Category.BANCO,
                        "Banco de horas",
                        bank_net,
                        False,
                        "líquido estimado na faixa de IR do holerite",
                    )
                )
        elif p.kind is PayslipKind.DECIMO_TERCEIRO:
            entries.append(Entry(day, Category.DECIMO, _thirteenth_label(p), p.net, False))
        elif p.kind is PayslipKind.PLR:
            entries.append(Entry(day, Category.PLR, "PLR", p.net, False))
        elif p.kind is PayslipKind.FERIAS:
            leave = p.vacation
            detail = (
                f"gozo {leave.leave_start:%d/%m} a {leave.leave_end:%d/%m}"
                if leave and leave.leave_start and leave.leave_end
                else ""
            )
            entries.append(Entry(day, Category.FERIAS, "Férias", p.net, False, detail))
        else:
            entries.append(Entry(day, Category.OUTROS, "Outros", p.net, False))
    return entries


def _thirteenth_label(p: Payslip) -> str:
    descriptions = " ".join(_plain(line.description) for line in p.lines)
    if "2A PARCELA" in descriptions:
        return "13º · 2ª parcela"
    if "1A PARCELA" in descriptions:
        return "13º · 1ª parcela"
    return "13º salário"


def year_taxes(
    docs: Sequence[Payslip], year: int, calendar: BusinessCalendar, december_payday: int = 30
) -> dict[str, Decimal]:
    """INSS e IR retidos no ano. O recibo de férias não conta quando a folha do mês de gozo
    já repete os mesmos impostos (ela desconta o recibo como adiantamento)."""
    in_year = [p for p in docs if cash_day(p, calendar, december_payday).year == year]
    vacation_advances = {
        line.deduction
        for p in in_year
        if p.kind is PayslipKind.FOLHA
        for line in p.lines
        if _plain(line.description).startswith("ADIANTAMENTO CONF")
    }
    counted = [p for p in in_year if not (p.kind is PayslipKind.FERIAS and p.net in vacation_advances)]
    return {"inss": sum((_inss(p) for p in counted), D(0)), "irrf": sum((_irrf(p) for p in counted), D(0))}


def salary_changes(docs: Sequence[Payslip]) -> list[tuple[str, Decimal]]:
    """(competência, salário-base) a cada mudança, da mais antiga para a mais nova."""
    changes: list[tuple[str, Decimal]] = []
    for p in sorted((p for p in docs if p.kind is PayslipKind.FOLHA and p.base_salary), key=lambda p: p.competence):
        if not changes or changes[-1][1] != p.base_salary:
            changes.append((p.competence, p.base_salary))  # type: ignore[arg-type]
    return changes


# -- o que deve entrar até dezembro ------------------------------------------------------


def require_basis(docs: Sequence[Payslip], year: int) -> Basis:
    """A base do salário pelos holerites; sem holerite de folha com salário, um erro que a tela mostra."""
    basis = build_basis(docs, year)
    if basis is None:
        raise MissingDataError("Nenhum holerite de salário encontrado. Coloque os PDFs na pasta de holerites.")
    return basis


def build_basis(docs: Sequence[Payslip], year: int) -> Basis | None:
    folhas = sorted((p for p in docs if p.kind is PayslipKind.FOLHA), key=lambda p: p.competence)
    with_salary = [p for p in docs if p.base_salary]
    if not folhas or not with_salary:
        return None
    salary = max(with_salary, key=lambda p: (p.competence, p.paid_on or date.min)).base_salary
    inss = next((_inss(p) for p in reversed(folhas) if _inss(p) > 0), D(0))
    advances = [p for p in docs if p.kind is PayslipKind.ADIANTAMENTO and p.base_salary]
    latest_advance = max(advances, key=lambda p: p.paid_on or date.min) if advances else None
    ratio = (latest_advance.net / latest_advance.base_salary).quantize(D("0.0001")) if latest_advance else D("0.4")
    others = [_other_deductions(p) for p in folhas[-3:]]
    return Basis(salary, inss, ratio, cents(D(statistics.median(others))), year)  # type: ignore[arg-type]


def _other_deductions(p: Payslip) -> Decimal:
    """Descontos recorrentes da folha (refeição, contribuição, empréstimo...).

    A coparticipação médica fica de fora: varia com o uso e só entra quando o extrato dela chega.
    """
    total = D(0)
    for line in p.lines:
        desc = _plain(line.description)
        if any(k in desc for k in ("INSS", "I.N.S.S", "IRRF", "I.R.R.F", "ADIANTAMENTO", "FERIAS", "COPART")):
            continue
        total += line.deduction
    return total


def project(
    docs: Sequence[Payslip],
    actual: Sequence[Entry],
    basis: Basis,
    year: int,
    today: date,
    calendar: BusinessCalendar,
    bank_payments: Sequence[BankPayment] = (),
    december_payday: int = 30,
) -> tuple[list[Entry], str]:
    """Entradas previstas do mês seguinte ao último holerite de cada tipo até dezembro."""
    projected: list[Entry] = []
    in_year = [p for p in docs if cash_day(p, calendar, december_payday).year == year]

    def last_month(kind: PayslipKind) -> int:
        months = [cash_day(p, calendar, december_payday).month for p in in_year if p.kind is kind]
        return max(months, default=0)

    # Adiantamento quinzenal: dia 15 (ou o dia útil anterior).
    for month in range(last_month(PayslipKind.ADIANTAMENTO) + 1, 13):
        day = _previous_business_day(date(year, month, 15), calendar)
        if day >= today:
            pct = f"{basis.advance_ratio * 100:.0f}"
            projected.append(Entry(day, Category.SALARIO, ADVANCE, basis.advance, True, f"{pct}% do salário-base"))

    # Folha mensal, com o banco de horas que o módulo Banco de horas prevê para aquele holerite.
    bank_by_day: dict[date, Decimal] = {}
    for payment in bank_payments:
        if payment.pay_date.year == year and payment.gross > 0:
            bank_by_day[payment.pay_date] = bank_by_day.get(payment.pay_date, D(0)) + payment.gross
    regular = basis.folha_net()
    for month in range(last_month(PayslipKind.FOLHA) + 1, 13):
        day = payday(year, month, calendar, december_payday)
        if day < today:
            continue
        projected.append(
            Entry(
                day,
                Category.SALARIO,
                PAYROLL,
                regular,
                True,
                "salário-base menos INSS, IR, adiantamento e descontos recorrentes",
            )
        )
        bank_gross = sum((g for d, g in bank_by_day.items() if d.year == year and d.month == month), D(0))
        if bank_gross > 0:
            bank_net = basis.folha_net(bank_gross) - regular
            projected.append(
                Entry(
                    day,
                    Category.BANCO,
                    "Banco de horas",
                    bank_net,
                    True,
                    "previsão do módulo Banco de horas, no seu ritmo recente",
                )
            )

    thirteenth, note = _project_thirteenth(in_year, basis, year, today, calendar)
    projected.extend(thirteenth)
    projected.extend(_project_plr(docs, actual, year, today, calendar))
    return sorted(projected, key=lambda e: e.day), note


@dataclass(frozen=True)
class ThirteenthPlan:
    """13º do ano: o que já saiu e o valor cheio estimado (bruto)."""

    avos: Decimal
    averages: Decimal  # média mensal de variáveis que entra no 13º
    full: Decimal  # 13º bruto do ano, com médias
    first: Payslip | None  # recibo da 1ª parcela, se já saiu
    first_value: Decimal  # 1ª parcela (real ou estimada)
    second_paid: bool


def thirteenth_plan(in_year: Sequence[Payslip], basis: Basis) -> ThirteenthPlan:
    parcels = [p for p in in_year if p.kind is PayslipKind.DECIMO_TERCEIRO]
    first = next((p for p in parcels if _thirteenth_label(p).endswith("1ª parcela")), None)
    second = next((p for p in parcels if _thirteenth_label(p).endswith("2ª parcela")), None)
    folhas = [p for p in in_year if p.kind is PayslipKind.FOLHA]
    months_worked = len({p.competence for p in folhas}) or 12
    avos = first.reference("1A PARCELA") if first and first.reference("1A PARCELA") else D(min(12, months_worked))
    if avos == 0:
        avos = D(12)
    variable = sum(
        (
            sum_lines(p.lines, "earning", prefixes=VARIABLE_PREFIXES)
            for p in folhas
            if _month(p.competence)[1] <= NOVEMBER
        ),
        D(0),
    )
    # Média de jan (ou da admissão) a nov: 12 avos = 11 meses; 7 avos (admissão em junho) = 6 meses.
    # Vem dos avos e não das folhas na pasta, para um holerite faltando não inflar a média.
    averages = cents(variable / max(1, min(11, int(avos) - 1)))
    full = cents((basis.salary + averages) * avos / 12)
    first_value = first.net if first else cents(basis.salary * avos / 12 / 2)
    return ThirteenthPlan(avos, averages, full, first, first_value, second is not None)


def _project_thirteenth(
    in_year: Sequence[Payslip], basis: Basis, year: int, today: date, calendar: BusinessCalendar
) -> tuple[list[Entry], str]:
    plan = thirteenth_plan(in_year, basis)
    if plan.second_paid:
        return [], ""
    avos, averages, full, first, first_value = plan.avos, plan.averages, plan.full, plan.first, plan.first_value
    entries: list[Entry] = []
    if not first:
        day = _previous_business_day(date(year, 11, 30), calendar)
        if day >= today:
            entries.append(
                Entry(
                    day, Category.DECIMO, "13º · 1ª parcela", first_value, True, "metade do salário-base, sem descontos"
                )
            )
    inss = min(basis.inss, full)
    tax = irrf(full, inss, year)
    second_net = cents(full - first_value - inss - tax)
    without_averages = cents(basis.salary * avos / 12)
    plain = cents(
        without_averages
        - first_value
        - min(basis.inss, without_averages)
        - irrf(without_averages, min(basis.inss, without_averages), year)
    )
    day = _previous_business_day(date(year, 12, 20), calendar)
    note = ""
    if day >= today:
        detail = (
            f"13º de {int(avos)}/12 avos com média de variáveis de R$ {brl_number(averages)}/mês, "
            f"menos 1ª parcela, INSS e IR. Sem as médias: R$ {brl_number(plain)}."
        )
        entries.append(Entry(day, Category.DECIMO, "13º · 2ª parcela", second_net, True, detail))
        note = detail
    return entries, note


def _project_plr(
    docs: Sequence[Payslip], actual: Sequence[Entry], year: int, today: date, calendar: BusinessCalendar
) -> list[Entry]:
    """PLR que caiu no mesmo mês do ano passado e ainda não caiu neste ano."""
    done = {e.day.month for e in actual if e.category is Category.PLR and e.day.year == year}
    entries = []
    for p in docs:
        if p.kind is not PayslipKind.PLR or not p.paid_on or p.paid_on.year != year - 1 or p.paid_on.month in done:
            continue
        day = _previous_business_day(p.paid_on.replace(year=year), calendar)
        if day >= today:
            entries.append(Entry(day, Category.PLR, "PLR", p.net, True, "mesmo valor do mesmo mês do ano passado"))
    return entries


def vacation_info(docs: Sequence[Payslip]) -> Vacation:
    recibos = [p for p in docs if p.kind is PayslipKind.FERIAS]
    if not recibos:
        return Vacation()
    latest = max(recibos, key=lambda p: p.paid_on or date.min)
    info = latest.vacation
    vacation = Vacation(paid_on=latest.paid_on, net=latest.net)
    if info:
        vacation = replace(vacation, leave_start=info.leave_start, leave_end=info.leave_end)
        if info.accrual_end:
            next_end = _add_year(info.accrual_end)
            vacation = replace(vacation, next_right=next_end + timedelta(days=1), deadline=_add_year(next_end))
    return vacation


def _add_year(day: date) -> date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:  # 29/02
        return day.replace(year=day.year + 1, day=28)
