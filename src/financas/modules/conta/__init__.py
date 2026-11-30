"""Módulo Conta: extrato da conta corrente (Pix, boletos, débitos) como fonte de saídas e entradas."""

from financas.modules.base import ModuleSpec
from financas.modules.conta.router import router

SPEC = ModuleSpec(id="conta", title="Conta corrente", router=router, group="Saídas")
