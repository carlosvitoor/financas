"""Fluxo do módulo Salário: tudo que entra pelos holerites (líquido), com a previsão até dezembro."""

from __future__ import annotations

from datetime import date

from financas.core.errors import AppError
from financas.core.flows import ENTRADA, FlowItem, FlowResult, FlowSource
from financas.modules.salario.presenter import LABELS


def salary_flows(ctx, year: int, today: date) -> FlowResult:
    from financas.modules.salario.router import get_service

    result = FlowResult(
        sources=[FlowSource("salario", "Salário", ENTRADA, "#/salario")],
        notes=[
            "Salário, banco de horas, 13º, férias e PLR: valores líquidos dos holerites, com a previsão da aba Salário até dezembro."
        ],
    )
    try:
        service = get_service(ctx)
        report = service.report(year)
        result.years = set(service.years())
    except AppError as error:
        result.warnings.append(f"Salário fora da conta: {error.message}")
        return result
    result.warnings.extend(report.warnings)
    result.items = [
        FlowItem(f"{e.day.year}-{e.day.month:02d}", "salario", e.category.value, LABELS[e.category], e.net, e.projected)
        for e in report.entries
    ]
    return result
