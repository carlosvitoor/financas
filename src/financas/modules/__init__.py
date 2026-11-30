"""Registro dos módulos (telas) do sistema.

Para adicionar uma tela: crie `modules/<nome>/` com um `SPEC` e inclua-o em MODULES.
"""

from __future__ import annotations

from dataclasses import replace

from financas.modules.banco_horas import SPEC as BANCO_HORAS
from financas.modules.banco_horas.datasets import DATASETS as PONTO_DATA
from financas.modules.base import GROUPS, ModuleSpec
from financas.modules.cartoes import SPEC as CARTOES
from financas.modules.cartoes.datasets import DATASETS as CARTOES_DATA
from financas.modules.cartoes.flows import card_flows
from financas.modules.categorias import SPEC as CATEGORIAS
from financas.modules.conta import SPEC as CONTA
from financas.modules.conta.datasets import DATASETS as CONTA_DATA
from financas.modules.conta.flows import account_flows
from financas.modules.economia import SPEC as ECONOMIA
from financas.modules.entradas import SPEC as ENTRADAS
from financas.modules.explorar import SPEC as EXPLORAR
from financas.modules.extrato import SPEC as EXTRATO
from financas.modules.fgts import SPEC as FGTS
from financas.modules.fixas import SPEC as FIXAS
from financas.modules.fluxo import SPEC as FLUXO
from financas.modules.fluxo.datasets import DATASETS as FLUXO_DATA
from financas.modules.mercado_livre import SPEC as MERCADO_LIVRE
from financas.modules.mercado_livre.flows import sales_flows
from financas.modules.negocios import SPEC as NEGOCIOS
from financas.modules.patrimonio import SPEC as PATRIMONIO
from financas.modules.salario import SPEC as SALARIO
from financas.modules.salario.datasets import DATASETS as SALARIO_DATA
from financas.modules.salario.flows import salary_flows

# Módulos que movimentam dinheiro declaram `flows` (core/flows.py); Entradas x Saídas junta todos.
SALARIO = replace(SALARIO, flows=salary_flows)
MERCADO_LIVRE = replace(MERCADO_LIVRE, flows=sales_flows)
CARTOES = replace(CARTOES, flows=card_flows)
CONTA = replace(CONTA, flows=account_flows, datasets=CONTA_DATA)

# Módulos com dados que valem explorar declaram `datasets` (core/datasets.py); Monte sua visão junta todos.
SALARIO = replace(SALARIO, datasets=SALARIO_DATA)
BANCO_HORAS = replace(BANCO_HORAS, datasets=PONTO_DATA)
CARTOES = replace(CARTOES, datasets=CARTOES_DATA)
FLUXO = replace(FLUXO, datasets=FLUXO_DATA)

# Ordem do menu: por grupo (GROUPS) e, dentro do grupo, a ordem desta lista.
_ORDER = (
    FLUXO,
    EXPLORAR,
    EXTRATO,
    ECONOMIA,
    CATEGORIAS,
    ENTRADAS,
    SALARIO,
    BANCO_HORAS,
    MERCADO_LIVRE,
    NEGOCIOS,
    CARTOES,
    CONTA,
    FIXAS,
    PATRIMONIO,
    FGTS,
)
MODULES: tuple[ModuleSpec, ...] = tuple(sorted(_ORDER, key=lambda m: GROUPS.index(m.group)))

__all__ = ["MODULES", "ModuleSpec"]
