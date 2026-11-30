"""Módulo Entradas: entrada líquida mês a mês, somando todas as fontes."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="entradas", title="Resumo mensal", router=router, group="Entradas")
