"""Módulo Negócios: entradas (compradores) x saídas (fornecedores) de uma atividade, pela conta corrente.

Não declara `flows`: os mesmos Pix já entram em Entradas x Saídas pela conta corrente.
"""

from financas.core.modules import ModuleSpec
from financas.modules.negocios.router import router

SPEC = ModuleSpec(id="negocios", title="Negócios", router=router, group="Entradas")
