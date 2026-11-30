"""Módulo Salário: painel do que entrou e do que deve entrar até o fim do ano."""

from financas.modules.base import ModuleSpec
from financas.modules.salario.router import router

SPEC = ModuleSpec(id="salario", title="Salário", router=router)
