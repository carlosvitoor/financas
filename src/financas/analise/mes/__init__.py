"""Mês a mês: um mês de cada vez (o atual, os que passaram e os próximos), com calendário e o que entra e sai."""

from financas.analise.mes.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="mes", title="Mês a mês", router=router, subject="analise", group="Visão geral")
