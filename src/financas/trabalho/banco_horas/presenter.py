"""Converte o relatório de aplicação no formato da API (dinheiro em reais, tempo em minutos)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from financas.core.units import round_minutes, to_money
from financas.trabalho.banco_horas.domain.ledger import DayChange
from financas.trabalho.banco_horas.infra.timesheet_repository import TimesheetData
from financas.trabalho.banco_horas.report import BankReport, DayReport, PaymentReport
from financas.trabalho.banco_horas.schemas import (
    BalanceOut,
    ClosingOut,
    CycleOut,
    DayChangeOut,
    DayOut,
    HistoryOut,
    HourValueOut,
    IngestedFileOut,
    IngestionOut,
    PaceOut,
    PaymentOut,
    PeriodOut,
    ProfileOut,
    SummaryOut,
)


def _money(value: Decimal) -> float:
    return float(to_money(value))


def _br(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def present_summary(report: BankReport, projection: bool = False) -> SummaryOut:
    net = report.profile.net_ratio
    payments = [_payment(p, net) for p in report.payments]
    upcoming = [p for p in report.payments if p.pay_date >= report.as_of]
    last = report.payments[-1]
    remaining = sum((p.gross for p in upcoming), Decimal(0))
    return SummaryOut(
        generated_at=datetime.now(),
        as_of=report.as_of,
        cycle_start=report.cycle_start,
        cycle_end=report.cycle_end,
        balance_now=BalanceOut(
            minutes=round_minutes(report.balance_now_minutes),
            gross=_money(report.balance_now_gross),
            net=_money(report.balance_now_gross * net),
        ),
        next_payment=_payment(upcoming[0], net) if upcoming else None,
        closing=ClosingOut(
            date=report.cycle_end,
            pay_date=last.pay_date,
            minutes=round_minutes(report.closing_minutes),
            gross=_money(report.closing_gross),
            net=_money(report.closing_gross * net),
        ),
        remaining=BalanceOut(minutes=0, gross=_money(remaining), net=_money(remaining * net)),
        periods=[
            PeriodOut(
                start=p.period.start,
                end=p.period.end,
                status=p.status,
                applied_minutes=round_minutes(p.applied),
                projected_minutes=round_minutes(p.projected),
                total_minutes=round_minutes(p.total),
                into_bank_minutes=round_minutes(p.into_bank),
                excess_minutes=round_minutes(p.excess),
                missing_days=p.missing_days,
                absent_days=p.absent_days,
            )
            for p in report.periods
        ],
        payments=payments,
        hour_values=[
            HourValueOut(
                label=h.label,
                into_bank=float(h.into_bank),
                over_normal_pct=float(round(h.over_normal_pct)),
                gross=_money(h.gross),
                gross_with_dsr=_money(h.gross_with_dsr),
                net=_money(h.net),
            )
            for h in report.hour_values
        ],
        history=[
            HistoryOut(
                competence=h.competence,
                paid_on=h.paid_on,
                minutes=round_minutes(h.minutes),
                bank_gross=_money(h.bank_gross),
                dsr_gross=_money(h.dsr_gross),
                total_gross=_money(h.bank_gross + h.dsr_gross),
                net_estimate=_money((h.bank_gross + h.dsr_gross) * (1 - h.ir_rate)),
            )
            for h in report.history
        ],
        profile=ProfileOut(
            salary=_money(report.profile.salary),
            hourly_rate=_money(report.profile.hourly_rate),
            dsr_pct=float(report.profile.dsr_ratio * 100),
            ir_pct=float(report.profile.ir_rate * 100),
            net_pct=float(net * 100),
            sources=report.profile.provenance,
        ),
        pace=PaceOut(minutes_per_workday=round_minutes(report.pace_minutes), sample_days=report.pace_sample_days),
        projection=projection,
        warnings=_warnings(report),
        files=report.file_names,
    )


def present_days(days: list[DayReport]) -> list[DayOut]:
    return [
        DayOut(
            day=d.day,
            kind=d.kind,
            punches=[f"{m // 60 % 24:02d}:{m % 60:02d}" for m in d.punches],
            worked_minutes=d.worked_minutes,
            credit_minutes=round_minutes(d.credit),
        )
        for d in days
    ]


def _payment(payment: PaymentReport, net: Decimal) -> PaymentOut:
    return PaymentOut(
        competence=payment.competence,
        pay_date=payment.pay_date,
        period_start=payment.period.start,
        period_end=payment.period.end,
        status=payment.status,
        excess_minutes=round_minutes(payment.excess_minutes),
        bank_paid_minutes=round_minutes(payment.bank_paid_minutes),
        gross=_money(payment.gross),
        net=_money(payment.gross * net),
    )


def _warnings(report: BankReport) -> list[str]:
    messages = list(report.ingestion_warnings)
    for day in report.open_days:
        if day == report.as_of:
            messages.append(
                f"{_br(day)} ainda está sem a batida de saída: o dia entra no banco quando o espelho trouxer a saída."
            )
        else:
            messages.append(f"{_br(day)} tem entrada sem saída e ficou fora do banco. Confira o ponto no portal.")
    for p in report.periods:
        span = f"{_br(p.period.start)} a {_br(p.period.end)}"
        if p.missing_days:
            messages.append(f"Faltam {p.missing_days} dia(s) do período {span} nos arquivos de ponto.")
        if p.absent_days:
            messages.append(
                f"{p.absent_days} dia(s) útil(eis) sem batida em {span} foram tratados como 0h (folga ou feriado local)."
            )
    return messages


def present_ingestion(data: TimesheetData) -> IngestionOut:
    all_changes = sorted(
        (c for ledger in data.cycles for c in ledger.changes), key=lambda c: (c.day, c.at), reverse=True
    )
    as_of = max(
        (ledger.latest_punched_day() for ledger in data.cycles if ledger.latest_punched_day()), default=date.min
    )
    return IngestionOut(
        files=[IngestedFileOut(**vars(f)) for f in data.report.files],
        cycles=[
            CycleOut(
                start=ledger.start,
                end=ledger.end,
                status="closed" if ledger.end < as_of else "open",
                days=len(ledger.days),
                punched_days=sum(1 for s in ledger.days.values() if s.record.has_punches),
                updated_at=ledger.updated_at,
            )
            for ledger in reversed(data.cycles)
        ],
        changes=[_change(c) for c in all_changes[:100]],
        conflicts=[_change(c) for c in data.report.conflicts],
        warnings=data.report.warnings,
    )


def _clock(punches: tuple[int, ...]) -> list[str]:
    return [f"{m // 60 % 24:02d}:{m % 60:02d}" for m in punches]


def _change(change: DayChange) -> DayChangeOut:
    return DayChangeOut(
        day=change.day, old=_clock(change.old), new=_clock(change.new), source=change.source, at=change.at
    )
