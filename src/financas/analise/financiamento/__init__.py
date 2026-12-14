"""Financiamento: simula e acompanha as amortizações (abatendo as últimas parcelas) e quanto de juros elas poupam."""

from financas.analise.financiamento.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="financiamento", title="Financiamento", router=router, subject="analise", group="Patrimônio")
