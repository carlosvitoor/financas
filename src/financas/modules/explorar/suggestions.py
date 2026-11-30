"""Visões prontas para começar. São só perguntas (fonte + agrupamento + métricas): nada pessoal."""

from __future__ import annotations


def _view(id_, name, dataset, chart, measures, group=None, split=None, filters=(), sort="key", limit=None):
    return {
        "id": f"sug-{id_}",
        "name": name,
        "dataset": dataset,
        "chart": chart,
        "suggested": True,
        "query": {
            "measures": list(measures),
            "group": group,
            "split": split,
            "filters": list(filters),
            "sort": sort,
            "limit": limit,
        },
    }


def _last(field, days):
    return {"field": field, "op": "last_days", "value": days}


SUGGESTIONS = [
    _view(
        "ganho-hora",
        "Quanto ganho por hora",
        "ganho-hora",
        "lines",
        [
            {"agg": "ratio", "field": "liquido", "field2": "trabalhadas"},
            {"agg": "ratio", "field": "bruto", "field2": "trabalhadas"},
            {"agg": "sum", "field": "trabalhadas"},
            {"agg": "sum", "field": "liquido"},
        ],
        group={"field": "mes", "bucket": "month"},
        filters=[_last("mes", 365)],
    ),
    _view(
        "horas-semana",
        "Horas trabalhadas por semana",
        "ponto",
        "columns",
        [{"agg": "sum", "field": "trabalhadas"}, {"agg": "sum", "field": "extras"}],
        group={"field": "data", "bucket": "week"},
        filters=[_last("data", 120)],
    ),
    _view(
        "horarios",
        "Que horas eu chego e saio",
        "ponto",
        "table",
        [
            {"agg": "avg", "field": "entrada"},
            {"agg": "avg", "field": "saida"},
            {"agg": "avg", "field": "trabalhadas"},
            {"agg": "count"},
        ],
        group={"field": "data", "bucket": "weekday"},
        filters=[{"field": "batida", "op": "in", "value": ["Sim"]}, _last("data", 120)],
    ),
    _view(
        "extras-tipo",
        "Horas extras por tipo de dia",
        "ponto",
        "columns",
        [{"agg": "sum", "field": "extras"}],
        group={"field": "data", "bucket": "month"},
        split={"field": "tipo"},
        filters=[_last("data", 365)],
    ),
    _view(
        "cartao-grupo",
        "Para onde vai o dinheiro do cartão",
        "cartoes",
        "columns",
        [{"agg": "sum", "field": "valor"}, {"agg": "share", "field": "valor"}, {"agg": "count"}],
        group={"field": "grupo"},
        filters=[_last("data", 90)],
        sort="desc",
    ),
    _view(
        "cartao-mes",
        "Cartão mês a mês, por grupo",
        "cartoes",
        "columns",
        [{"agg": "sum", "field": "valor"}],
        group={"field": "fatura", "bucket": "month"},
        split={"field": "grupo"},
        filters=[_last("fatura", 365)],
    ),
    _view(
        "fluxo-mes",
        "Entradas x saídas por mês",
        "fluxo",
        "columns",
        [{"agg": "sum", "field": "valor"}],
        group={"field": "mes", "bucket": "month"},
        split={"field": "direcao"},
        filters=[_last("mes", 365)],
    ),
    _view(
        "conta-quem",
        "Para quem mais sai dinheiro da conta",
        "conta",
        "table",
        [{"agg": "sum", "field": "valor"}, {"agg": "count"}],
        group={"field": "quem"},
        filters=[
            {"field": "direcao", "op": "in", "value": ["Saída"]},
            {"field": "conta", "op": "in", "value": ["Sim"]},
            _last("data", 180),
        ],
        sort="desc",
        limit=15,
    ),
    _view(
        "holerites-ano",
        "Líquido dos holerites por ano",
        "holerites",
        "columns",
        [{"agg": "sum", "field": "liquido"}],
        group={"field": "competencia", "bucket": "year"},
        split={"field": "tipo"},
    ),
]
