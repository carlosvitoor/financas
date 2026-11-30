"""Módulo Categorias: a lista única de grupos e categorias (extrato + cartões) e o que falta classificar."""

from financas.modules.base import ModuleSpec
from financas.modules.categorias.router import router

SPEC = ModuleSpec(id="categorias", title="Categorias", router=router, group="Visão geral")
