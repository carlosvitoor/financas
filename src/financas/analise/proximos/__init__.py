"""Próximos meses: o que já está contratado até a última parcela e quanto sobra para o resto."""

from financas.analise.proximos.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="proximos", title="Próximos meses", router=router, subject="analise", group="Visão geral")
