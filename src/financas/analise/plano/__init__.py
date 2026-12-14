"""Plano de economia: quanto guardar em cada mês, em que dia mandar para o cofrinho e quanto sobra para gastar."""

from financas.analise.plano.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="plano", title="Plano de economia", router=router, subject="analise", group="Patrimônio")
