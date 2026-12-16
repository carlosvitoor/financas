"""Porta de entrada do módulo Onde economizar (tela isolada: nada de fora usa)."""

from financas.gastos.economizar.domain import Watch, build_watches

__all__ = ["Watch", "build_watches"]
