"""Tela Revenda: pedidos aos fornecedores e vendas aos clientes, registrados por formulário."""

from financas.core.modules import ModuleSpec
from financas.revenda.registro.router import router

SPEC = ModuleSpec(id="revenda", title="Revenda", router=router, subject="revenda")
