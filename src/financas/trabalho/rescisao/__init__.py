"""Módulo Rescisão: quanto cai na conta saindo hoje (pedindo as contas ou demitido) e quanto do FGTS dá para sacar."""

from financas.core.modules import ModuleSpec
from financas.trabalho.rescisao.router import router

SPEC = ModuleSpec(id="rescisao", title="Rescisão", router=router, subject="trabalho", group="Entradas")
