"""Mês atual: o que já entrou e saiu, o que ainda vai (só o que já se sabe), calendário e saldo dia a dia."""

from financas.analise.mes.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="mes", title="Mês atual", router=router, subject="analise", group="Visão geral")
