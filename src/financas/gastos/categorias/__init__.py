"""Módulo Categorias: a lista única de grupos e categorias (extrato + cartões) e o que falta classificar."""

from financas.core.modules import ModuleSpec
from financas.gastos.categorias.router import router

SPEC = ModuleSpec(id="categorias", title="Categorias", router=router, subject="gastos", group="Visão geral")
