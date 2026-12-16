"""Módulo Cartão de benefícios: quanto cai por mês em cada categoria e para onde dá para mover o saldo."""

from financas.core.modules import ModuleSpec
from financas.gastos.beneficios.router import router

SPEC = ModuleSpec(id="beneficios", title="Cartão de benefícios", router=router, subject="gastos", group="Saídas")
