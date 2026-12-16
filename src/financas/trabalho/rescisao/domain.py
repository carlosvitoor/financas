"""Rescisão: quanto cai na conta saindo hoje, pedindo as contas ou demitido sem justa causa, e o FGTS.

Função pura sobre holerites já lidos. Regras da CLT usadas:
- saldo de salário = salário / 30 x dias do mês até a saída; banco de horas ainda não pago entra junto.
  Os dois têm INSS e IR (como uma folha);
- 13º proporcional: 1/12 por mês do ano com 15 dias ou mais, com a média das variáveis, menos a 1ª parcela
  já recebida. INSS e IR à parte (como o 13º);
- férias vencidas (30 dias por período completo não tirado) e proporcionais (1/12 por mês do período
  aquisitivo com 15 dias ou mais), mais 1/3. Não têm INSS nem IR (são indenizadas);
- sem justa causa: aviso prévio indenizado de 30 dias + 3 por ano completo (até 90), sem INSS nem IR. Ele
  conta como tempo de serviço: os avos de 13º e de férias vão até o fim do aviso. FGTS: saca o saldo todo e
  recebe a multa de 40% sobre ele;
- pedindo as contas: sem aviso cumprido, a empresa pode descontar 30 dias de salário (pode também dispensar).
  O FGTS fica na conta e não tem multa;
- a empresa paga em até 10 dias depois da saída (CLT 477).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from financas.core import months
from financas.core.payroll import BusinessCalendar
from financas.trabalho.ferias.api import add_year, average_items, competences
from financas.trabalho.holerites.api import Payslip, PayslipKind
from financas.trabalho.salario.api import Basis, irrf, thirteenth_plan

D = Decimal
ZERO = D(0)
FULL = 30
MONTH_MIN_DAYS = 15  # fração de 15 dias ou mais conta como mês inteiro (13º e férias)
NOTICE_BASE, NOTICE_PER_YEAR, NOTICE_MAX = 30, 3, 90  # Lei 12.506/2011
PAY_DEADLINE = 10  # dias para a empresa pagar (CLT 477 §6)
FGTS_RATE = D("0.08")
FGTS_FINE = D("0.40")
ADVANCE_DAY = 15
# INSS 2026 (progressivo): limite de cada faixa e alíquota. A soma no teto dá o desconto máximo do holerite.
INSS_BANDS: tuple[tuple[Decimal, Decimal], ...] = (
    (D("1621.00"), D("0.075")),
    (D("2902.84"), D("0.09")),
    (D("4354.27"), D("0.12")),
    (D("8475.55"), D("0.14")),
)


def cents(value: Decimal) -> Decimal:
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def inss(value: Decimal, ceiling: Decimal) -> Decimal:
    """INSS progressivo; no teto vale o desconto da última folha (`ceiling`)."""
    if value >= INSS_BANDS[-1][0]:
        return ceiling
    total, floor = ZERO, ZERO
    for limit, rate in INSS_BANDS:
        if value > floor:
            total += (min(value, limit) - floor) * rate
        floor = limit
    return min(cents(total), ceiling)


@dataclass(frozen=True)
class Line:
    label: str
    earning: Decimal = ZERO
    deduction: Decimal = ZERO
    taxed: bool = True  # False: indenizado, sem INSS nem IR


@dataclass(frozen=True)
class Fgts:
    """O que se sabe do FGTS hoje (vem da tela de FGTS)."""

    balance: Decimal  # saldo estimado hoje
    pending: Decimal  # depósitos já gerados pelos holerites que ainda não venceram


@dataclass(frozen=True)
class Option:
    id: str
    title: str
    lines: tuple[Line, ...]
    gross: Decimal  # tudo o que a rescisão paga, antes dos descontos
    deductions: Decimal
    net: Decimal  # o que cai na conta
    notice_days: int  # aviso indenizado (0 se não houver)
    contract_end: date  # fim do contrato contando o aviso indenizado
    fgts_deposit: Decimal  # 8% que a rescisão deposita no FGTS
    fgts_total: Decimal  # saldo do FGTS depois da rescisão
    fgts_fine: Decimal  # multa de 40% (só sem justa causa)
    fgts_withdraw: Decimal  # o que dá para sacar agora
    net_if_waived: Decimal | None = None  # pedindo as contas: líquido se a empresa dispensar o aviso


@dataclass
class Termination:
    today: date
    admission: date
    service_years: int
    service_months: int
    pay_until: date
    salary: Decimal
    thirteenth_averages: Decimal  # média mensal das variáveis no 13º (e no aviso)
    vacation_averages: Decimal  # média mensal das variáveis do período de férias em curso
    vacation_period_start: date
    fgts: Fgts
    bank_hours: Decimal  # banco de horas ainda não pago (bruto)
    options: list[Option]
    warnings: list[str] = field(default_factory=list)


def year_avos(admission: date, end: date, year: int) -> int:
    """Meses do ano com 15 dias ou mais de contrato (de `admission` até `end`)."""
    count = 0
    for month in range(1, 13):
        first = max(date(year, month, 1), admission)
        last = min(months.month_start(date(year, month, 1), 1) - timedelta(days=1), end)
        if (last - first).days + 1 >= MONTH_MIN_DAYS:
            count += 1
    return count


def period_avos(start: date, end: date) -> int:
    """Avos de férias do período aquisitivo que começou em `start`: 1 por mês (ou fração de 15 dias)."""
    count = 0
    while count < 12:  # noqa: PLR2004 - 12 avos
        month_end = months.add(start, count + 1) - timedelta(days=1)
        if month_end <= end:
            count += 1
            continue
        if (end - months.add(start, count)).days + 1 >= MONTH_MIN_DAYS:
            count += 1
        break
    return count


def service_length(admission: date, day: date) -> tuple[int, int]:
    """(anos, meses) completos de casa."""
    total = (day.year - admission.year) * 12 + day.month - admission.month - (day.day < admission.day)
    return total // 12, total % 12


def _admission(docs: Sequence[Payslip]) -> tuple[date | None, list[str]]:
    """Começo do primeiro período aquisitivo = dia da admissão. Sem recibo de férias: o primeiro holerite."""
    starts = [p.vacation.accrual_start for p in docs if p.vacation and p.vacation.accrual_start]
    if starts:
        return min(starts), []
    folhas = sorted(p.competence for p in docs if p.kind is PayslipKind.FOLHA)
    if not folhas:
        return None, []
    first = date(int(folhas[0][:4]), int(folhas[0][5:]), 1)
    return first, [f"Sem recibo de férias, a admissão foi tomada como {first:%d/%m/%Y} (o primeiro holerite)."]


@dataclass(frozen=True)
class _Vacation:
    """Férias que a rescisão paga, até um dia de fim do contrato."""

    owed_days: int  # vencidas (não tiradas)
    avos: int  # proporcionais
    period_start: date


def _vacation(docs: Sequence[Payslip], admission: date, end: date) -> _Vacation:
    receipts = sorted((p for p in docs if p.vacation and p.vacation.accrual_end), key=lambda p: p.vacation.accrual_end)
    owed = 0
    start = admission
    if receipts:
        last_end = receipts[-1].vacation.accrual_end
        used = sum(
            int(p.reference("FERIAS") + p.reference("ABONO DE FERIAS"))
            for p in receipts
            if p.vacation.accrual_end == last_end
        )
        owed = max(FULL - used, 0)
        start = last_end + timedelta(days=1)
    while add_year(start) - timedelta(days=1) <= end:  # período completo e não tirado
        owed += FULL
        start = add_year(start)
    return _Vacation(owed, period_avos(start, end), start)


@dataclass(frozen=True)
class _Case:
    """Tudo o que é igual nos dois jeitos de sair."""

    docs: Sequence[Payslip]
    basis: Basis
    admission: date
    today: date
    calendar: BusinessCalendar
    thirteenth_avg: Decimal
    vacation_avg_of: Callable[[date], Decimal]  # média das variáveis de um período de férias
    first_parcel: Decimal  # 1ª parcela do 13º do ano, já recebida
    second_paid: bool
    bank: Decimal
    fgts: Fgts


def _thirteenth(case: _Case, end: date) -> tuple[list[Line], Decimal]:
    """13º do ano da saída (menos a 1ª parcela) e, se o aviso passar do ano, os avos do ano seguinte.

    Devolve as linhas e o 13º cheio, base do INSS e do IR.
    """
    lines, full_total = [], ZERO
    for year in range(case.today.year, end.year + 1):
        avos = year_avos(case.admission, end, year)
        if not avos or (year == case.today.year and case.second_paid):
            continue
        full = cents((case.basis.salary + case.thirteenth_avg) * avos / 12)
        paid = case.first_parcel if year == case.today.year else ZERO
        full_total += full
        text = f"13º de {year} ({avos}/12)" + (", já sem a 1ª parcela que você recebeu" if paid else "")
        if full > paid:
            lines.append(Line(text, full - paid))
    return lines, full_total


def _vacation_lines(case: _Case, end: date) -> list[Line]:
    vac = _vacation(case.docs, case.admission, end)
    base = case.basis.salary + case.vacation_avg_of(vac.period_start)
    lines = []
    if vac.owed_days:
        owed = cents(base / FULL * vac.owed_days)
        lines += [
            Line(f"Férias vencidas ({vac.owed_days} dias)", owed, taxed=False),
            Line("1/3 das férias vencidas", cents(owed / 3), taxed=False),
        ]
    if vac.avos:
        prop = cents(base * vac.avos / 12)
        lines += [
            Line(f"Férias proporcionais ({vac.avos}/12)", prop, taxed=False),
            Line("1/3 das férias proporcionais", cents(prop / 3), taxed=False),
        ]
    return lines


def _deductions(case: _Case, monthly: Decimal, thirteenth_full: Decimal, *, fired: bool) -> list[Line]:
    basis, today = case.basis, case.today
    inss_month = inss(monthly, basis.inss)
    lines = [
        Line("INSS do saldo de salário", deduction=inss_month),
        Line("IR do saldo de salário", deduction=irrf(monthly, inss_month, today.year)),
    ]
    if thirteenth_full:
        inss_13 = inss(thirteenth_full, basis.inss)
        lines += [
            Line("INSS do 13º", deduction=inss_13),
            Line("IR do 13º", deduction=irrf(thirteenth_full, inss_13, today.year)),
        ]
    advance_day = today.replace(day=ADVANCE_DAY)
    while not case.calendar.is_business_day(advance_day):
        advance_day -= timedelta(days=1)
    if today >= advance_day:
        lines.append(Line("Adiantamento do mês, já recebido", deduction=basis.advance))
    lines.append(Line("Outros descontos da folha", deduction=basis.other_deductions))
    if not fired:
        lines.append(Line("Aviso prévio não cumprido (30 dias)", deduction=basis.salary))
    return [x for x in lines if x.deduction]


def _option(case: _Case, sid: str, title: str, *, fired: bool) -> Option:
    salary, today = case.basis.salary, case.today
    years, _ = service_length(case.admission, today)
    notice = min(NOTICE_BASE + NOTICE_PER_YEAR * years, NOTICE_MAX) if fired else 0
    end = today + timedelta(days=notice)

    days = min(today.day, FULL)
    monthly = [Line(f"Saldo de salário ({days} dias de {today:%m/%Y})", cents(salary / FULL * days))]
    if case.bank > 0:
        monthly.append(Line("Banco de horas e horas extras ainda não pagas", cents(case.bank)))
    notice_lines = (
        [
            Line(
                f"Aviso prévio indenizado ({notice} dias)",
                cents((salary + case.thirteenth_avg) / FULL * notice),
                taxed=False,
            )
        ]
        if notice
        else []
    )
    thirteenth, thirteenth_full = _thirteenth(case, end)
    monthly_value = sum((x.earning for x in monthly), ZERO)
    lines = [
        *monthly,
        *notice_lines,
        *thirteenth,
        *_vacation_lines(case, end),
        *_deductions(case, monthly_value, thirteenth_full, fired=fired),
    ]
    gross = sum((x.earning for x in lines), ZERO)
    deductions = sum((x.deduction for x in lines), ZERO)
    net = gross - deductions

    # FGTS: 8% de tudo o que a rescisão paga, menos as férias indenizadas.
    fgts_base = sum((x.earning for x in [*monthly, *notice_lines, *thirteenth]), ZERO)
    deposit = cents(fgts_base * FGTS_RATE)
    fgts_total = cents(case.fgts.balance + case.fgts.pending + deposit)
    fine = cents(fgts_total * FGTS_FINE) if fired else ZERO
    return Option(
        id=sid,
        title=title,
        lines=tuple(lines),
        gross=gross,
        deductions=deductions,
        net=net,
        notice_days=notice,
        contract_end=end,
        fgts_deposit=deposit,
        fgts_total=fgts_total,
        fgts_fine=fine,
        fgts_withdraw=fgts_total + fine if fired else ZERO,
        net_if_waived=None if fired else net + salary,
    )


def build_termination(  # noqa: PLR0913 - as peças vêm prontas do serviço
    docs: Sequence[Payslip],
    basis: Basis,
    fgts: Fgts,
    bank: Decimal,
    calendar: BusinessCalendar,
    today: date,
    hours_divisor: int = 200,
) -> Termination | None:
    """None quando não há holerite de salário para saber a admissão."""
    admission, warnings = _admission(docs)
    if admission is None:
        return None
    in_year = [p for p in docs if p.competence.startswith(f"{today.year}-")]
    plan = thirteenth_plan(in_year, basis)
    hourly = basis.salary / hours_divisor
    last_folha = max((p.competence for p in docs if p.kind is PayslipKind.FOLHA), default="")

    def vacation_avg(period_start: date) -> Decimal:
        window = [c for c in competences(period_start) if c <= last_folha]
        items = average_items(docs, window, hourly, [])
        return cents(sum((i.value for i in items), ZERO) / max(len(window), 1))

    case = _Case(
        docs=docs,
        basis=basis,
        admission=admission,
        today=today,
        calendar=calendar,
        thirteenth_avg=plan.averages,
        vacation_avg_of=vacation_avg,
        first_parcel=(plan.first.gross_total or plan.first.net) if plan.first else ZERO,
        second_paid=plan.second_paid,
        bank=bank,
        fgts=fgts,
    )
    years, months_ = service_length(admission, today)
    current = _vacation(docs, admission, today)
    return Termination(
        today=today,
        admission=admission,
        service_years=years,
        service_months=months_,
        pay_until=today + timedelta(days=PAY_DEADLINE),
        salary=basis.salary,
        thirteenth_averages=plan.averages,
        vacation_averages=vacation_avg(current.period_start),
        vacation_period_start=current.period_start,
        fgts=fgts,
        bank_hours=cents(bank),
        options=[
            _option(case, "pedido", "Pedindo as contas", fired=False),
            _option(case, "demissao", "Demitido sem justa causa", fired=True),
        ],
        warnings=warnings,
    )
