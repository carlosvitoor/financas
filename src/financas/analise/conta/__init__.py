"""Tela Conta corrente: o seu comportamento na conta (Pix, débitos e entradas avulsas, por assunto), sem o
que outras telas já mostram (faturas, salário, fixas, Revenda, Mercado Livre, cofrinhos)."""

from financas.analise.conta.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="conta", title="Conta corrente", router=router, subject="analise", group="Saídas")
