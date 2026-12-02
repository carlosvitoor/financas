"""Módulo Onde economizar: padrões de gasto (cartões + conta) com estimativa de economia e o que fazer.

Não declara `flows`: só analisa o que as outras fontes já trazem.
"""

from financas.analise.economia.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="economia", title="Onde economizar", router=router, subject="analise", group="Visão geral")
