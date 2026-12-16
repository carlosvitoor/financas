"""De onde vêm os dados do Banco de horas (o conector): espelhos de ponto na pasta, consolidados em
data/processado/ponto, e os holerites. O resto da área só recebe o serviço montado."""

from __future__ import annotations

from financas.core.filecache import FileCache
from financas.trabalho.banco_horas.domain.rules import BankRules
from financas.trabalho.banco_horas.infra.timesheet_ingestor import TimesheetIngestor
from financas.trabalho.banco_horas.infra.timesheet_repository import TimesheetRepository
from financas.trabalho.banco_horas.infra.timesheet_store import TimesheetStore
from financas.trabalho.banco_horas.service import BancoHorasService
from financas.trabalho.holerites.api import payroll_profiles, payslip_repository

RULES = BankRules()


def build_service(ctx, projection: bool) -> BancoHorasService:
    """O serviço com as peças compartilhadas do contexto (usado também por Salário e FGTS)."""
    return BancoHorasService(
        timesheets=ctx.singleton("banco_horas.timesheets", lambda: _timesheets(ctx)),
        payslips=payslip_repository(ctx),
        profiles=payroll_profiles(ctx),
        calendar=ctx.calendar,
        rules=RULES,
        december_payday=ctx.settings.payroll.december_payday,
        projection=projection,
    )


def _timesheets(ctx) -> TimesheetRepository:
    store = TimesheetStore(ctx.data_dir("ponto"))
    return TimesheetRepository(
        TimesheetIngestor(ctx.sources["timesheets"], FileCache(), store, RULES), ctx.settings.start
    )
