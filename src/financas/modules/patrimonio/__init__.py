"""Módulo Patrimônio: conta, cofrinho e FGTS, e a projeção de quanto do cofrinho sobra nos próximos meses."""

from financas.modules.base import ModuleSpec
from financas.modules.patrimonio.router import router

SPEC = ModuleSpec(id="patrimonio", title="Visão do patrimônio", router=router, group="Patrimônio")
