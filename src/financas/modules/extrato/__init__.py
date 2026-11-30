"""Módulo Extrato explicado: o extrato da conta dividido por assunto, conferido e fechado com o saldo."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="extrato", title="Extrato explicado", router=router, group="Visão geral")
