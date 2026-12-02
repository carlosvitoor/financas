"""Módulo Banco de horas."""

from financas.core.modules import ModuleSpec
from financas.trabalho.banco_horas.router import router

SPEC = ModuleSpec(id="banco-horas", title="Banco de horas", router=router, subject="trabalho")
