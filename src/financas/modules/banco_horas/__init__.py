"""Módulo Banco de horas."""

from financas.modules.banco_horas.router import router
from financas.modules.base import ModuleSpec

SPEC = ModuleSpec(id="banco-horas", title="Banco de horas", router=router)
