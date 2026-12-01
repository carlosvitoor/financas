"""Porta de entrada do módulo Onde economizar."""

from financas.modules.economia.service import normal_salary
from financas.modules.economia.store import SettingsStore

__all__ = ["SettingsStore", "normal_salary"]
