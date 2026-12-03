"""Módulo Mapear Pix (provisório): quem é cada pessoa dos Pix da conta, antes de refazer Negócios.

Não declara `flows`: os Pix já entram em Entradas x Saídas pela conta corrente.
"""

from financas.analise.pix.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="pix", title="Mapear Pix", router=router, subject="analise", group="Visão geral")
