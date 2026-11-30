"""Módulo Banco de horas."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="banco-horas", title="Banco de horas", router=router)
