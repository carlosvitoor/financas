"""Módulo Conta: extrato da conta corrente (Pix, boletos, débitos) como fonte de saídas e entradas."""

from ..base import ModuleSpec
from .router import router

SPEC = ModuleSpec(id="conta", title="Conta corrente", router=router, group="Saídas")
