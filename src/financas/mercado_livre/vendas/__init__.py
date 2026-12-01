"""Módulo Mercado Livre: lucro das vendas a partir de uma planilha simples (custo e recebido)."""

from financas.core.modules import ModuleSpec
from financas.mercado_livre.vendas.router import router

SPEC = ModuleSpec(id="mercado-livre", title="Mercado Livre", router=router, subject="mercado_livre")
