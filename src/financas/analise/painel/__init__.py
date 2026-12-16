"""Tela Painel: o mês inteiro contra as suas metas (quanto sobrar, teto do variável) e as leituras que mais
pesam em reais, cada uma levando à tela de onde vem."""

from financas.analise.painel.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="painel", title="Painel", router=router, subject="analise", group="Visão geral")
