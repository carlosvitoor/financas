"""Módulo Entradas x Saídas: junta o fluxo de todas as fontes (ver core/flows.py)."""

from financas.analise.fluxo.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="fluxo", title="Entradas x Saídas", router=router, subject="analise", group="Visão geral")
