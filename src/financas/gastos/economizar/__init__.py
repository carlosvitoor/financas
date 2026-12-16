"""Módulo Onde economizar: quanto foi gasto por mês em cada lugar que você quer acompanhar."""

from financas.core.modules import ModuleSpec
from financas.gastos.economizar.router import router

SPEC = ModuleSpec(id="economizar", title="Onde economizar", router=router, subject="gastos", group="Saídas")
