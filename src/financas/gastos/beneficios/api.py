"""Porta de entrada do módulo Cartão de benefícios."""

from __future__ import annotations

from financas.gastos.beneficios.domain import Benefit, BenefitFixed, MonthUse, build_benefit, build_fixed, month_uses
from financas.gastos.beneficios.presenter import present_benefit_fixed
from financas.gastos.beneficios.schemas import BenefitFixedOut


def benefit_fixed(ctx) -> list[BenefitFixed]:
    """Despesas fixas pagas com o cartão de benefícios (config/settings.json → beneficio.fixed)."""
    return build_fixed([(f.name, f.category, f.amount, f.every, f.day, f.first) for f in ctx.settings.beneficio.fixed])


def benefit_months(ctx, first: str, count: int) -> list[MonthUse]:
    """O que cai e o que sobra em cada categoria do cartão de benefícios, `count` meses a partir de `first`."""
    cfg = ctx.settings.beneficio
    benefit = build_benefit(cfg.name, cfg.monthly)
    return month_uses(benefit, benefit_fixed(ctx), first, count, ctx.calendar) if benefit else []


__all__ = [
    "Benefit",
    "BenefitFixed",
    "BenefitFixedOut",
    "MonthUse",
    "benefit_fixed",
    "benefit_months",
    "build_benefit",
    "build_fixed",
    "present_benefit_fixed",
]
