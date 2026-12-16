"""Módulo Despesas fixas: o que se repete todo mês nos cartões e na conta, e as parcelas em andamento."""

from financas.core.modules import ModuleSpec
from financas.gastos.fixas.router import router

SPEC = ModuleSpec(id="fixas", title="Despesas fixas", router=router, subject="gastos", group="Saídas")
