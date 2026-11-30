"""Módulo Categorias: a lista única de grupos e categorias (extrato + cartões) e o que falta classificar."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="categorias", title="Categorias", router=router, group="Visão geral")
