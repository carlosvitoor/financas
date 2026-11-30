"""Junta o fluxo de todos os módulos que declaram `flows` (ver core/flows.py)."""

from __future__ import annotations

from datetime import date

from financas.core.errors import AppError
from financas.core.flows import FlowResult


def collect(ctx, year: int, today: date, direction: str | None = None) -> FlowResult:
    """Fluxo de todos os módulos (ou só de uma direção). Um módulo com erro vira aviso."""
    from financas.modules import MODULES  # importado aqui: este módulo também faz parte de MODULES

    total = FlowResult()
    for module in MODULES:
        if module.flows is None:
            continue
        try:
            result = module.flows(ctx, year, today)
        except AppError as error:
            total.warnings.append(f"{module.title} fora da conta: {error.message}")
            continue
        if direction:
            keep = {s.id for s in result.sources if s.direction == direction}
            result = FlowResult(
                sources=[s for s in result.sources if s.id in keep],
                items=[i for i in result.items if i.source in keep],
                years=result.years if keep else set(),
                warnings=result.warnings if keep else [],
                notes=result.notes if keep else [],
            )
        total.extend(result)
    return total
