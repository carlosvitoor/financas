"""Módulo Entradas: entrada líquida mês a mês, somando todas as fontes."""

from financas.core.modules import ModuleSpec
from financas.modules.entradas.router import router

SPEC = ModuleSpec(id="entradas", title="Resumo mensal", router=router, group="Entradas")
