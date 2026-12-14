"""Módulo Férias: quando dá para tirar e quanto cai na conta tirando 30 dias ou vendendo 10."""

from financas.core.modules import ModuleSpec
from financas.trabalho.ferias.router import router

SPEC = ModuleSpec(id="ferias", title="Férias", router=router, subject="trabalho", group="Entradas")
