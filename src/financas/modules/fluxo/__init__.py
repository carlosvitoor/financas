"""Módulo Entradas x Saídas: junta o fluxo de todas as fontes (ver core/flows.py)."""

from financas.core.modules import ModuleSpec
from financas.modules.fluxo.router import router

SPEC = ModuleSpec(id="fluxo", title="Entradas x Saídas", router=router, group="Visão geral")
