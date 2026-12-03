"""Porta de entrada da camada de análise: as telas que ela entrega ao sistema."""

from __future__ import annotations

from dataclasses import replace

from financas.analise.economia import SPEC as ECONOMIA_SPEC
from financas.analise.entradas import SPEC as ENTRADAS_SPEC
from financas.analise.explorar import SPEC as EXPLORAR_SPEC
from financas.analise.extrato import SPEC as EXTRATO_SPEC
from financas.analise.fluxo import SPEC as _FLUXO
from financas.analise.fluxo.datasets import DATASETS as _FLUXO_DATA
from financas.analise.mes import SPEC as MES_SPEC
from financas.analise.negocios import SPEC as NEGOCIOS_SPEC
from financas.analise.patrimonio import SPEC as PATRIMONIO_SPEC
from financas.analise.proximos import SPEC as PROXIMOS_SPEC

# Entradas x Saídas também publica a tabela "Entradas e saídas" para Monte sua visão.
FLUXO_SPEC = replace(_FLUXO, datasets=_FLUXO_DATA)

__all__ = [
    "ECONOMIA_SPEC",
    "ENTRADAS_SPEC",
    "EXPLORAR_SPEC",
    "EXTRATO_SPEC",
    "FLUXO_SPEC",
    "MES_SPEC",
    "NEGOCIOS_SPEC",
    "PATRIMONIO_SPEC",
    "PROXIMOS_SPEC",
]
