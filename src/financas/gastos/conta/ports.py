"""Contrato de uma fonte de extratos da conta: o que o resto do sistema precisa, venha de onde vier.

Hoje a fonte é "PDFs numa pasta" (`repository.AccountRepository`). Outra origem (Open Finance, OFX, outro
programa) é outra classe com estes métodos, escolhida em `sources.py`; nada mais muda.
"""

from __future__ import annotations

from typing import Protocol

from financas.gastos.conta.models import AccountStatement
from financas.gastos.conta.repository import Loaded


class AccountSource(Protocol):
    def load(self) -> Loaded:
        """Os lançamentos (cada dia uma vez só), os extratos, o titular e os lançamentos futuros anunciados."""
        ...

    def add(self, content: bytes) -> tuple[AccountStatement, bool]:
        """Guarda um extrato recebido pela tela. (extrato, substituiu um que já havia?)"""
        ...
