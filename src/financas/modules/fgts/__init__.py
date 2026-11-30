"""Módulo FGTS: depósitos dos holerites, rendimento observado e saldo previsto."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="fgts", title="FGTS", router=router, group="Patrimônio")
