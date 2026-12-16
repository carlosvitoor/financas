"""Porta de entrada da camada de análise: as telas que ela entrega ao sistema."""

from __future__ import annotations

from financas.analise.apartamento import SPEC as APARTAMENTO_SPEC
from financas.analise.conta import SPEC as CONTA_SPEC
from financas.analise.financiamento import SPEC as FINANCIAMENTO_SPEC
from financas.analise.inicio import SPEC as INICIO_SPEC
from financas.analise.mes import SPEC as MES_SPEC
from financas.analise.painel import SPEC as PAINEL_SPEC
from financas.analise.patrimonio import SPEC as PATRIMONIO_SPEC
from financas.analise.plano import SPEC as PLANO_SPEC

__all__ = [
    "APARTAMENTO_SPEC",
    "CONTA_SPEC",
    "FINANCIAMENTO_SPEC",
    "INICIO_SPEC",
    "MES_SPEC",
    "PAINEL_SPEC",
    "PATRIMONIO_SPEC",
    "PLANO_SPEC",
]
