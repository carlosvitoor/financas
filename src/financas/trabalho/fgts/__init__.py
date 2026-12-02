"""Módulo FGTS: depósitos dos holerites, rendimento observado e saldo previsto."""

from financas.core.modules import ModuleSpec
from financas.trabalho.fgts.router import router

SPEC = ModuleSpec(id="fgts", title="FGTS", router=router, subject="trabalho", group="Patrimônio")
