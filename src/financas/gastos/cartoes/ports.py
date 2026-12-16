"""Contrato de uma fonte de faturas: o que o resto do sistema precisa, venha de onde vier.

Hoje a fonte é "PDFs numa pasta" (`repository.StatementRepository`). Outra origem (Open Finance, planilha,
outro programa) é outra classe com estes métodos, escolhida em `sources.py`; nada mais muda.
"""

from __future__ import annotations

from typing import Protocol

from financas.gastos.cartoes.models import Statement
from financas.gastos.cartoes.repository import Loaded


class CardSource(Protocol):
    def load(self) -> Loaded:
        """Todas as faturas (uma por cartão e mês), com os avisos de leitura."""
        ...

    def add(self, content: bytes) -> tuple[Statement, bool]:
        """Guarda uma fatura recebida pela tela. (fatura, substituiu uma que já havia?)"""
        ...

    def cards(self) -> list[str]:
        """Cartões que têm fatura."""
        ...
