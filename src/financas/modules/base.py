"""Contrato que todo módulo cumpre para entrar no sistema."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import APIRouter

if TYPE_CHECKING:
    from datetime import date

    from financas.context import AppContext
    from financas.core.datasets import DatasetSpec
    from financas.core.flows import FlowResult

# Grupos do menu lateral, na ordem em que aparecem.
GROUPS = ("Visão geral", "Entradas", "Saídas", "Patrimônio")

# Fluxo de dinheiro do módulo: (contexto, ano, hoje) -> FlowResult. Ver core/flows.py.
FlowsFn = Callable[["AppContext", int, "date"], "FlowResult"]


@dataclass(frozen=True)
class ModuleSpec:
    id: str  # slug da URL e da pasta web/modules/<id>
    title: str  # nome no menu
    router: APIRouter
    group: str = "Entradas"  # um de GROUPS
    flows: FlowsFn | None = None  # se o módulo movimenta dinheiro, aparece em Entradas x Saídas
    datasets: tuple[DatasetSpec, ...] = ()  # tabelas que a tela "Monte sua visão" pode explorar (core/datasets.py)

    def __post_init__(self) -> None:
        if self.group not in GROUPS:
            raise ValueError(f"Grupo desconhecido para o módulo {self.id}: {self.group}")
