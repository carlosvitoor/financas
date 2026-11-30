"""Suas decisões pessoais, fora do código: data/processado/preferencias.json.

O código tem padrões neutros; o arquivo guarda o que é seu (o que você considera necessidade, despesas
pagas por sessão semanal, custos do Mercado Livre...). Campo ausente no arquivo = padrão.
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field


class Preferences(BaseModel):
    # Onde economizar: necessidade x desejo
    necessidade_grupos: set[str] = Field(default_factory=lambda: {"Moradia", "Saúde", "Dívidas e taxas", "Pets"})
    necessidade_categorias: set[str] = Field(default_factory=lambda: {"Metrô, ônibus e trem", "Combustível e estacionamento"})
    nao_necessidade: set[str] = Field(default_factory=set)        # dentro de um grupo de necessidade, mas para você é desejo
    orcamento_manter: dict[str, Decimal] = Field(default_factory=dict)   # fração do gasto de hoje que fica no orçamento (0 a 1)
    meses_recentes: int = 3                                        # gastos: os últimos meses inteiros
    dias_para_parou: int = 45                                      # sem aparecer há mais que isso: você parou
    # Despesas fixas pagas por sessão semanal (o Pix paga as sessões desde o anterior): preço da sessão
    sessoes_semanais: dict[str, Decimal] = Field(default_factory=dict)
    # Negócio Mercado Livre: categorias que são custo de estoque (o resultado = vendas - estoque)
    custos_mercado_livre: set[str] = Field(default_factory=set)

    @classmethod
    def load(cls, path: Path | None) -> "Preferences":
        if path is None or not path.exists():
            return cls()
        return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))


DEFAULTS = Preferences()
