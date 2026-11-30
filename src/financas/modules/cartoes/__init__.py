"""Módulo Cartões: faturas de cartão de crédito, insights, assinaturas e parcelas."""

from financas.modules.base import ModuleSpec
from financas.modules.cartoes.router import router

SPEC = ModuleSpec(id="cartoes", title="Cartões", router=router, group="Saídas")
