"""Módulo Negócios: entradas (compradores) x saídas (fornecedores) de uma atividade, pela conta corrente.

Não declara `flows`: os mesmos Pix já entram em Entradas x Saídas pela conta corrente.
"""

from financas.analise.negocios.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="negocios", title="Negócios", router=router, subject="analise", group="Entradas")
