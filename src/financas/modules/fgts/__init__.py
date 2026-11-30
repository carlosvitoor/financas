"""Módulo FGTS: depósitos dos holerites, rendimento observado e saldo previsto."""

from financas.modules.base import ModuleSpec
from financas.modules.fgts.router import router

SPEC = ModuleSpec(id="fgts", title="FGTS", router=router, group="Patrimônio")
