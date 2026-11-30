"""Módulo Salário: painel do que entrou e do que deve entrar até o fim do ano."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="salario", title="Salário", router=router)
