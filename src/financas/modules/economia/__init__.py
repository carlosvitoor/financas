"""Módulo Onde economizar: padrões de gasto (cartões + conta) com estimativa de economia e o que fazer.

Não declara `flows`: só analisa o que as outras fontes já trazem.
"""

from financas.modules.base import ModuleSpec
from financas.modules.economia.router import router

SPEC = ModuleSpec(id="economia", title="Onde economizar", router=router, group="Visão geral")
