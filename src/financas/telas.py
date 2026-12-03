"""Registro das telas do sistema completo: junta as portas dos assuntos e da camada de análise.

Cada assunto (Trabalho, Gastos, Mercado Livre, Revenda) e a análise entregam as telas já ligadas ao que
publicam (`flows` para Entradas x Saídas, `datasets` para Monte sua visão). Aqui só se decide
quais entram e em que ordem aparecem no menu. Tela nova: publique o SPEC na porta e inclua-o em _ORDER.
"""

from __future__ import annotations

from financas.analise.api import ECONOMIA_SPEC as ECONOMIA
from financas.analise.api import ENTRADAS_SPEC as ENTRADAS
from financas.analise.api import EXPLORAR_SPEC as EXPLORAR
from financas.analise.api import EXTRATO_SPEC as EXTRATO
from financas.analise.api import FLUXO_SPEC as FLUXO
from financas.analise.api import MES_SPEC as MES
from financas.analise.api import NEGOCIOS_SPEC as NEGOCIOS
from financas.analise.api import PATRIMONIO_SPEC as PATRIMONIO
from financas.analise.api import PROXIMOS_SPEC as PROXIMOS
from financas.core.modules import GROUPS, ModuleSpec
from financas.gastos.api import CARTOES_SPEC as CARTOES
from financas.gastos.api import CATEGORIAS_SPEC as CATEGORIAS
from financas.gastos.api import CONTA_SPEC as CONTA
from financas.gastos.api import FIXAS_SPEC as FIXAS
from financas.mercado_livre.api import MERCADO_LIVRE_SPEC as MERCADO_LIVRE
from financas.revenda.api import REVENDA_SPEC as REVENDA
from financas.trabalho.api import BANCO_HORAS_SPEC as BANCO_HORAS
from financas.trabalho.api import FGTS_SPEC as FGTS
from financas.trabalho.api import SALARIO_SPEC as SALARIO

# Ordem do menu: por grupo (GROUPS) e, dentro do grupo, a ordem desta lista.
_ORDER = (
    MES,
    PROXIMOS,
    FLUXO,
    EXPLORAR,
    EXTRATO,
    ECONOMIA,
    CATEGORIAS,
    ENTRADAS,
    SALARIO,
    BANCO_HORAS,
    MERCADO_LIVRE,
    REVENDA,
    NEGOCIOS,
    CARTOES,
    CONTA,
    FIXAS,
    PATRIMONIO,
    FGTS,
)
MODULES: tuple[ModuleSpec, ...] = tuple(sorted(_ORDER, key=lambda m: GROUPS.index(m.group)))

__all__ = ["MODULES", "ModuleSpec"]
