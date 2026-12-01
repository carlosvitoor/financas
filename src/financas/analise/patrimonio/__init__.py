"""Módulo Patrimônio: conta, cofrinho e FGTS, e a projeção de quanto do cofrinho sobra nos próximos meses."""

from financas.analise.patrimonio.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="patrimonio", title="Visão do patrimônio", router=router, subject="analise", group="Patrimônio")
