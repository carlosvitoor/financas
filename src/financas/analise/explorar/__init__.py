"""Módulo Monte sua visão: agrupa, filtra e mede os dados de qualquer módulo (ver core/datasets.py)."""

from financas.analise.explorar.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="explorar", title="Monte sua visão", router=router, subject="analise", group="Visão geral")
