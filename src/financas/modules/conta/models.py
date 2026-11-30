"""Extrato de conta corrente já lido do PDF."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class Entry:
    day: date
    kind: str                # tipo do lançamento como o banco escreve (ex.: "PIX ENVIADO", "PAGAMENTO DE BOLETO")
    description: str         # destinatário/origem ("" quando o banco não informa)
    amount: Decimal          # positivo = entrou na conta, negativo = saiu


@dataclass
class AccountStatement:
    bank: str
    holder: str              # titular (Pix de/para o próprio titular é transferência entre contas)
    account: str             # "agência/conta"
    start: date
    end: date
    issued: datetime | None
    opening: Decimal | None  # saldo antes do primeiro dia
    closing: Decimal | None  # saldo no fim do período
    entries: list[Entry] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    file_name: str = ""
    future: list[Entry] = field(default_factory=list)   # "Lançamentos futuros" anunciados (ex.: salário do dia 30)

    @property
    def full_month(self) -> bool:
        nxt = date(self.end.year + (self.end.month == 12), self.end.month % 12 + 1, 1)
        return self.start.day == 1 and (nxt - self.end).days == 1 and self.start.month == self.end.month

    @property
    def label(self) -> str:
        """Nome padrão do arquivo, sem o banco: AAAA-MM (mês inteiro) ou AAAA-MM-DD_a_AAAA-MM-DD."""
        if self.full_month:
            return f"{self.start:%Y-%m}"
        return f"{self.start:%Y-%m-%d}_a_{self.end:%Y-%m-%d}"
