"""Início: a primeira tela. Quanto dá para gastar até o próximo salário, guardar no mês, o imóvel e o que vem aí."""

from financas.analise.inicio.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="inicio", title="Início", router=router, subject="analise", group="Visão geral")
