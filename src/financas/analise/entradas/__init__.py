"""Módulo Entradas: entrada líquida mês a mês, somando todas as fontes."""

from financas.analise.entradas.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="entradas", title="Resumo mensal", router=router, subject="analise", group="Entradas")
