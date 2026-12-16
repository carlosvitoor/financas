"""Porta de entrada do módulo Plano de economia (tela isolada: nada de fora usa)."""

from financas.analise.plano.domain import Plan, PlanMonth, build_plan
from financas.analise.plano.service import PlanReport, build
from financas.core.snapshot import remembered

build_plan_report = remembered("plano")(build)

__all__ = ["Plan", "PlanMonth", "PlanReport", "build_plan", "build_plan_report"]
