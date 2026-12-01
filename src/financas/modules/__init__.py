"""Registro dos módulos (telas) do sistema.

Para adicionar uma tela: crie `modules/<nome>/` com um `SPEC` e inclua-o em MODULES.
"""

from __future__ import annotations

from dataclasses import replace

from financas.core.modules import GROUPS, ModuleSpec
from financas.gastos.api import CARTOES_SPEC as CARTOES
from financas.gastos.api import CATEGORIAS_SPEC as CATEGORIAS
from financas.gastos.api import CONTA_SPEC as CONTA
from financas.gastos.api import FIXAS_SPEC as FIXAS
from financas.modules.economia import SPEC as ECONOMIA
from financas.modules.entradas import SPEC as ENTRADAS
from financas.modules.explorar import SPEC as EXPLORAR
from financas.modules.extrato import SPEC as EXTRATO
from financas.modules.fluxo import SPEC as FLUXO
from financas.modules.fluxo.datasets import DATASETS as FLUXO_DATA
from financas.modules.mercado_livre import SPEC as MERCADO_LIVRE
from financas.modules.mercado_livre.flows import sales_flows
from financas.modules.negocios import SPEC as NEGOCIOS
from financas.modules.patrimonio import SPEC as PATRIMONIO
from financas.trabalho.api import BANCO_HORAS_SPEC as BANCO_HORAS
from financas.trabalho.api import FGTS_SPEC as FGTS
from financas.trabalho.api import SALARIO_SPEC as SALARIO

# Módulos que movimentam dinheiro declaram `flows` (core/flows.py); Entradas x Saídas junta todos.
# Os dos assuntos Trabalho e Gastos já vêm ligados de financas.<assunto>.api.
MERCADO_LIVRE = replace(MERCADO_LIVRE, flows=sales_flows)

# Módulos com dados que valem explorar declaram `datasets` (core/datasets.py); Monte sua visão junta todos.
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
