"""Módulo Mercado Livre: lucro das vendas a partir de uma planilha simples (custo e recebido)."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="mercado-livre", title="Mercado Livre", router=router)
