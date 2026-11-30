"""Módulo Mercado Livre: lucro das vendas a partir de uma planilha simples (custo e recebido)."""

from financas.modules.base import ModuleSpec
from financas.modules.mercado_livre.router import router

SPEC = ModuleSpec(id="mercado-livre", title="Mercado Livre", router=router)
