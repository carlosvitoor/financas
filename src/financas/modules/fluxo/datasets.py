"""Entradas e saídas para a tela "Monte sua visão": exatamente o que soma nos totais de Entradas x Saídas."""

from __future__ import annotations

from datetime import date

from financas.core.datasets import BOOL, MONEY, MONTH, TEXT, Dataset, DatasetSpec, Field
from financas.core.flows import ENTRADA
from financas.modules.fluxo.collect import collect
from financas.modules.fluxo.service import FluxoService


def _load(ctx, today: date) -> Dataset:
    service = FluxoService(lambda year: collect(ctx, year, today), today)
    current, current_items = service.counted(today.year)
    rows, warnings, notes = [], list(current.warnings), list(dict.fromkeys(current.notes))
    for year in sorted(current.years | {today.year}):
        items = current_items if year == today.year else service.counted(year)[1]
        for item, source in items:
            rows.append(
                {
                    "mes": item.month,
                    "direcao": "Entrada" if source.direction == ENTRADA else "Saída",
                    "fonte": source.label,
                    "categoria": item.category,
                    "grupo": item.group or item.category,
                    "previsto": item.projected,
                    "extrato": item.cash,
                    "valor": item.amount,
                }
            )
    fields = [
        Field("mes", "Mês", MONTH),
        Field("direcao", "Entrada ou saída", TEXT),
        Field("fonte", "Fonte", TEXT, "salário, cartão, conta, Mercado Livre..."),
        Field("categoria", "Categoria", TEXT),
        Field("grupo", "Grupo de categoria", TEXT),
        Field("previsto", "É previsão", BOOL),
        Field("extrato", "Veio do extrato", BOOL),
        Field("valor", "Valor", MONEY),
    ]
    notes.append(
        "Mesmos números da tela Entradas x Saídas: nos meses com extrato, a fatura paga aparece como um valor só."
    )
    return Dataset(fields, rows, notes, warnings)


DATASETS = (
    DatasetSpec(
        "fluxo", "Entradas e saídas", "Cada linha é um valor que entra no total do mês em Entradas x Saídas.", _load
    ),
)
