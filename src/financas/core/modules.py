"""Contrato que todo módulo cumpre para entrar no sistema."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import APIRouter

# Áreas do menu lateral, na ordem em que aparecem. Cada área é um item do menu; as telas dela viram abas.
GROUPS = ("Início", "Gastos", "Contas e assinaturas", "Meta do imóvel", "Trabalho e negócios")
# Grupo que cada assunto declara para a tela (o registro em telas.py decide a área de verdade).
SUBJECT_GROUPS = ("Visão geral", "Entradas", "Saídas", "Patrimônio")


@dataclass(frozen=True)
class ModuleSpec:
    id: str  # slug da URL e da pasta web/telas/<subject>/<id>
    title: str  # nome no menu
    router: APIRouter
    subject: str  # pacote dono da tela (trabalho, gastos, mercado_livre, analise): pasta do front
    group: str = "Entradas"  # um de GROUPS (ou de SUBJECT_GROUPS, antes do registro)
    menu: bool = True  # False: a rota existe, mas a tela não aparece no menu

    def __post_init__(self) -> None:
        if self.group not in GROUPS + SUBJECT_GROUPS:
            raise ValueError(f"Grupo desconhecido para o módulo {self.id}: {self.group}")

    @property
    def page(self) -> str:
        """Endereço do script da tela, que o menu carrega."""
        return f"/telas/{self.subject}/{self.id}/page.js"
