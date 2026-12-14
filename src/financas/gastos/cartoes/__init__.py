"""Módulo Cartões: gestão das faturas: negócio x pessoal, teto, onde cortar e compromissos."""

from financas.core.modules import ModuleSpec
from financas.gastos.cartoes.router import router

SPEC = ModuleSpec(id="cartoes", title="Cartões", router=router, subject="gastos", group="Saídas")
