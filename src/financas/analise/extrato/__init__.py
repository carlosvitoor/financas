"""Módulo Extrato explicado: o extrato da conta dividido por assunto, conferido e fechado com o saldo."""

from financas.analise.extrato.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="extrato", title="Extrato explicado", router=router, subject="analise", group="Visão geral")
