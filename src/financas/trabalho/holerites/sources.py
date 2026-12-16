"""Acesso aos holerites e ao perfil de folha, criados uma vez por aplicação.

Quem cria estes objetos é o próprio assunto Trabalho (e não a infraestrutura comum): o contexto
só guarda a instância, para o cache dos PDFs já lidos durar entre uma tela e outra.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from financas.trabalho.holerites.copays import Copay, copays
from financas.trabalho.holerites.profile import PayrollProfileProvider
from financas.trabalho.holerites.repository import PayslipRepository

if TYPE_CHECKING:
    from financas.context import AppContext


def payslip_repository(ctx: AppContext) -> PayslipRepository:
    """Holerites em PDF da pasta configurada, com cache em data/processado/cache/holerites."""
    return ctx.singleton(
        "trabalho.holerites",
        lambda: PayslipRepository(ctx.sources["payslips"], ctx.file_cache("holerites")),
    )


def payslip_copays(ctx: AppContext) -> list[Copay]:
    """Os extratos de coparticipação que estão na pasta dos holerites."""
    return copays(ctx.sources["payslips"])


def payroll_profiles(ctx: AppContext) -> PayrollProfileProvider:
    """Salário, hora, DSR e IR: da configuração, ou lidos dos holerites."""
    return ctx.singleton(
        "trabalho.perfil-de-folha", lambda: PayrollProfileProvider(ctx.settings.payroll, payslip_repository(ctx))
    )
