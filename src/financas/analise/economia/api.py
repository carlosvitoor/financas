"""Porta de entrada do módulo Onde economizar."""

from financas.analise.economia.service import normal_salary
from financas.analise.economia.store import SettingsStore

__all__ = ["SettingsStore", "normal_salary"]
