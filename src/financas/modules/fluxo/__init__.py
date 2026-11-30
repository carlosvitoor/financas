"""Módulo Entradas x Saídas: junta o fluxo de todas as fontes (ver core/flows.py)."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="fluxo", title="Entradas x Saídas", router=router, group="Visão geral")
