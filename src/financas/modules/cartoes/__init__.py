"""Módulo Cartões: faturas de cartão de crédito, insights, assinaturas e parcelas."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="cartoes", title="Cartões", router=router, group="Saídas")
