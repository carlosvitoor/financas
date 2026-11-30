"""Módulo Monte sua visão: agrupa, filtra e mede os dados de qualquer módulo (ver core/datasets.py)."""

from financas.modules.base import ModuleSpec
from financas.modules.explorar.router import router

SPEC = ModuleSpec(id="explorar", title="Monte sua visão", router=router, group="Visão geral")
