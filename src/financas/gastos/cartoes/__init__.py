"""Módulo Cartões: faturas de cartão de crédito, insights, assinaturas e parcelas."""

from financas.core.modules import ModuleSpec
from financas.gastos.cartoes.router import router

SPEC = ModuleSpec(id="cartoes", title="Cartões", router=router, subject="gastos", group="Saídas")
