"""Módulo Monte sua visão: agrupa, filtra e mede os dados de qualquer módulo (ver core/datasets.py)."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="explorar", title="Monte sua visão", router=router, group="Visão geral")
