"""Módulo Salário: painel do que entrou e do que deve entrar até o fim do ano."""

from financas.core.modules import ModuleSpec
from financas.trabalho.salario.router import router

SPEC = ModuleSpec(id="salario", title="Salário", router=router, subject="trabalho")
