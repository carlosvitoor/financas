"""Módulo Conta: extrato da conta corrente (Pix, boletos, débitos) como fonte de saídas e entradas."""

from financas.core.modules import ModuleSpec
from financas.gastos.conta.router import router

SPEC = ModuleSpec(id="conta", title="Conta corrente", router=router, subject="gastos", group="Saídas")
