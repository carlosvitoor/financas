"""Porta de entrada do módulo Férias."""

from financas.trabalho.ferias.domain import add_year, average_items, competences
from financas.trabalho.ferias.router import get_service as ferias_service

__all__ = ["add_year", "average_items", "competences", "ferias_service"]
