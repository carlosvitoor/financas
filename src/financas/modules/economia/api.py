"""Porta de entrada do módulo Onde economizar."""

from .service import normal_salary
from .store import SettingsStore

__all__ = ["SettingsStore", "normal_salary"]
