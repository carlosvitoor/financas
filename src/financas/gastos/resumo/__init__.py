"""Gastos do mês: cartões e conta juntos, por grupo e categoria, um mês por vez."""

from financas.core.modules import ModuleSpec
from financas.gastos.resumo.router import router

SPEC = ModuleSpec(id="gastos", title="Gastos do mês", router=router, subject="gastos", group="Saídas")
