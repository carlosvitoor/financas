"""Contrato de fluxo de dinheiro: o que cada módulo põe de entrada e de saída, mês a mês.

Um módulo que movimenta dinheiro declara `flows` no seu ModuleSpec: uma função que recebe o
contexto e o ano e devolve um FlowResult. As telas de Entradas e de Entradas x Saídas só leem
esse contrato; não conhecem nenhum módulo. Para uma fonte nova aparecer nelas, basta o módulo
dela declarar `flows`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ENTRADA = "entrada"
SAIDA = "saida"


@dataclass(frozen=True)
class FlowSource:
    id: str            # único entre todos os módulos (ex.: "salario", "cartao-itau")
    label: str         # nome para exibir (ex.: "Cartão Itaú 9999")
    direction: str     # ENTRADA | SAIDA
    href: str          # tela de detalhe (ex.: "#/cartoes")


@dataclass(frozen=True)
class FlowItem:
    month: str         # "AAAA-MM" em que o dinheiro entra ou sai
    source: str        # FlowSource.id
    category_id: str   # estável, para cor e agrupamento (ex.: "banco_horas", "alimentacao")
    category: str      # nome para exibir
    amount: Decimal    # sempre positivo para gasto/receita; negativo = estorno/prejuízo
    projected: bool = False
    cash: bool = False         # veio do extrato da conta (o que de fato entrou/saiu)
    covers: str | None = None  # item de caixa que corresponde a outra fonte (ex.: salário do extrato = "salario")
    group: str = ""            # grupo da categoria (Moradia, Locomoção...; core/categorias.py); "" = a própria categoria


@dataclass
class CashBalance:
    """Saldo da conta no período: inicial + entradas - saídas + fora da conta = final."""
    opening: Decimal
    opening_day: date
    closing: Decimal
    closing_day: date
    outside: dict[str, Decimal] = field(default_factory=dict)          # mês -> líquido do que não é entrada/saída
    outside_reasons: dict[str, Decimal] = field(default_factory=dict)  # motivo -> líquido no período


@dataclass
class FlowResult:
    sources: list[FlowSource] = field(default_factory=list)
    items: list[FlowItem] = field(default_factory=list)
    years: set[int] = field(default_factory=set)       # anos com dados
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)       # como a fonte é contada (para "o que entra nessa conta")
    cash_months: set[str] = field(default_factory=set)  # meses cobertos pelo extrato da conta
    balance: CashBalance | None = None

    def extend(self, other: "FlowResult") -> None:
        self.sources.extend(other.sources)
        self.items.extend(other.items)
        self.years |= other.years
        self.warnings.extend(other.warnings)
        self.notes.extend(other.notes)
        self.cash_months |= other.cash_months
        self.balance = self.balance or other.balance


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_") or "outros"
