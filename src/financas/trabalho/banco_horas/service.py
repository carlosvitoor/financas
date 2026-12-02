"""Caso de uso: monta o relatório do banco de horas a partir dos dados e das regras."""

from __future__ import annotations

from calendar import SATURDAY, SUNDAY
from datetime import date, timedelta
from decimal import Decimal

from financas.core.calendar import BrazilCalendar
from financas.core.errors import MissingDataError, SourceUnavailableError
from financas.core.payroll import payday
from financas.trabalho.banco_horas.domain.caps import apply_monthly_caps
from financas.trabalho.banco_horas.domain.day_credit import daily_credit, is_off_day, worked_minutes
from financas.trabalho.banco_horas.domain.forecast import recent_pace
from financas.trabalho.banco_horas.domain.models import DayRecord, SubPeriod
from financas.trabalho.banco_horas.domain.payout import hour_values, payout_gross
from financas.trabalho.banco_horas.domain.periods import cycle_of
from financas.trabalho.banco_horas.domain.rules import BankRules
from financas.trabalho.banco_horas.infra.timesheet_ingestor import AddedTimesheet
from financas.trabalho.banco_horas.infra.timesheet_repository import TimesheetData, TimesheetRepository
from financas.trabalho.banco_horas.report import BankReport, DayReport, HistoryItem, PaymentReport, PeriodReport
from financas.trabalho.holerites.api import (
    BANK_PREFIX,
    DSR_PREFIX,
    PayrollProfile,
    PayrollProfileProvider,
    PayslipRepository,
)


class BancoHorasService:
    def __init__(
        self,
        timesheets: TimesheetRepository,
        payslips: PayslipRepository,
        profiles: PayrollProfileProvider,
        calendar: BrazilCalendar,
        rules: BankRules,
        december_payday: int = 30,
        projection: bool = False,
    ) -> None:
        self._timesheets = timesheets
        self._payslips = payslips
        self._profiles = profiles
        self._calendar = calendar
        self._rules = rules
        self._december_payday = december_payday
        self._projection = projection

    def report(self) -> BankReport:
        data = self._timesheets.load()
        punched = sorted(day for day, record in data.days.items() if record.has_punches)
        if not punched:
            raise MissingDataError(
                "Nenhum registro de ponto encontrado. Coloque o espelho de ponto na pasta configurada."
            )
        profile = self._profiles.current()
        as_of = punched[-1]
        subperiods = cycle_of(as_of, self._rules)
        # Sem projeção, dias futuros valem 0h: tudo reflete só o ponto já batido.
        pace, sample_days = self._pace(data.days, as_of, subperiods[0].start) if self._projection else (Decimal(0), 0)

        periods = [self._period_report(sp, data.days, as_of, pace) for sp in subperiods]
        balance_now = sum((self._applied_into_bank(p) for p in periods if p.period.start <= as_of), Decimal(0))
        closing = sum((p.into_bank for p in periods), Decimal(0))
        factor = 1 + profile.dsr_ratio
        rate, tiers = profile.hourly_rate, self._rules.payout_tiers
        payments = self._payments(periods, closing, profile)

        return BankReport(
            as_of=as_of,
            cycle_start=subperiods[0].start,
            cycle_end=subperiods[-1].end,
            periods=periods,
            payments=payments,
            balance_now_minutes=balance_now,
            balance_now_gross=payout_gross(balance_now, rate, tiers) * factor,
            closing_minutes=closing,
            closing_gross=payout_gross(closing, rate, tiers) * factor,
            pace_minutes=pace,
            pace_sample_days=sample_days,
            hour_values=hour_values(self._rules, rate, profile.dsr_ratio, profile.net_ratio),
            history=self._history(),
            profile=profile,
            file_names=[f.name for f in data.report.files],
            ingestion_warnings=data.report.warnings,
            open_days=sorted(d for d, r in data.days.items() if r.is_open and subperiods[0].start <= d <= as_of),
        )

    def add_timesheet(self, content: bytes) -> AddedTimesheet:
        """Recebe um espelho de ponto enviado pela tela."""
        return self._timesheets.add(content)

    def ingestion(self) -> TimesheetData:
        """Estado dos dados processados: arquivos, ciclos e alterações detectadas."""
        return self._timesheets.load()

    def cycle_days(self) -> list[DayReport]:
        """Dias do banco atual, até a última batida, com o crédito de cada um."""
        days = self.all_days()
        if not days:
            raise MissingDataError("Nenhum registro de ponto encontrado.")
        start = cycle_of(days[-1].day, self._rules)[0].start
        return [d for d in days if d.day >= start]

    def all_days(self) -> list[DayReport]:
        """Todos os dias já processados (de todos os ciclos), até a última batida, com o crédito de cada um."""
        data = self._timesheets.load()
        punched = [d for d, r in data.days.items() if r.has_punches]
        if not punched:
            return []
        as_of = max(punched)
        return [
            DayReport(
                day=r.day,
                kind="holiday"
                if self._calendar.is_holiday(r.day) or "feriado" in r.day_type.lower()
                else "sunday"
                if r.day.weekday() == SUNDAY
                else "saturday"
                if r.day.weekday() == SATURDAY
                else "workday",
                punches=r.punches,
                worked_minutes=worked_minutes(r, self._calendar, self._rules),
                credit=daily_credit(r, self._calendar, self._rules),
            )
            for r in sorted(data.days.values(), key=lambda r: r.day)
            if r.day <= as_of
        ]

    # -- etapas ---------------------------------------------------------------------------

    def _pace(self, days: dict[date, DayRecord], as_of: date, cycle_start: date) -> tuple[Decimal, int]:
        workdays = [
            daily_credit(r, self._calendar, self._rules)
            for r in sorted(days.values(), key=lambda r: r.day)
            if r.day >= cycle_start
            and r.has_punches
            and not r.is_open  # dia sem saída não entra no ritmo
            and r.day <= as_of
            and r.day.weekday() < SATURDAY
            and not is_off_day(r, self._calendar)
        ]
        sample = workdays[-self._rules.pace_window_days :]
        return recent_pace(workdays, self._rules.pace_window_days), len(sample)

    def _period_report(
        self, period: SubPeriod, days: dict[date, DayRecord], as_of: date, pace: Decimal
    ) -> PeriodReport:
        applied = projected = Decimal(0)
        missing = absent = 0
        day = period.start
        while day <= period.end:
            record = days.get(day)
            if day <= as_of:
                if record is None:
                    missing += 1
                else:
                    applied += daily_credit(record, self._calendar, self._rules)
                    if self._calendar.is_business_day(day) and not record.has_punches:
                        absent += 1
            elif self._calendar.is_business_day(day):
                projected += pace
            day += timedelta(days=1)
        caps = apply_monthly_caps(applied + projected, self._rules)
        status = "closed" if period.end <= as_of else ("running" if period.start <= as_of else "forecast")
        return PeriodReport(period, status, applied, projected, caps.into_bank, caps.excess, missing, absent)

    def _applied_into_bank(self, period: PeriodReport) -> Decimal:
        return apply_monthly_caps(period.applied, self._rules).into_bank

    def _payments(self, periods: list[PeriodReport], closing: Decimal, profile: PayrollProfile) -> list[PaymentReport]:
        factor = 1 + profile.dsr_ratio
        rate, tiers = profile.hourly_rate, self._rules.payout_tiers
        last = len(periods) - 1
        payments = []
        for index, period in enumerate(periods):
            end = period.period.end
            gross = period.excess / 60 * rate * self._rules.excess_rate * factor
            bank_paid = max(closing, Decimal(0)) if index == last else Decimal(0)
            if index == last:
                gross += payout_gross(closing, rate, tiers) * factor
            payments.append(
                PaymentReport(
                    competence=f"{end.year}-{end.month:02d}",
                    pay_date=payday(end.year, end.month, self._calendar, self._december_payday),
                    period=period.period,
                    status=period.status,
                    excess_minutes=period.excess,
                    bank_paid_minutes=bank_paid,
                    gross=gross,
                )
            )
        return payments

    def _history(self) -> list[HistoryItem]:
        try:
            payslips = self._payslips.all()[0]
        except SourceUnavailableError:
            return []
        return [
            HistoryItem(
                competence=p.competence,
                paid_on=p.paid_on,
                minutes=p.reference(BANK_PREFIX) * 60,
                bank_gross=p.earning(BANK_PREFIX),
                dsr_gross=p.earning(DSR_PREFIX),
                ir_rate=(p.ir_bracket_pct or Decimal("27.5")) / 100,
            )
            for p in payslips
            if p.earning(BANK_PREFIX) > 0
        ]
