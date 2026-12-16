"""Meta do apartamento: quanto juntar para comprar com o menor custo, quando você chega lá e como fica o mês depois."""

from financas.analise.apartamento.router import router
from financas.core.modules import ModuleSpec

SPEC = ModuleSpec(id="apartamento", title="Apartamento", router=router, subject="analise", group="Patrimônio")
