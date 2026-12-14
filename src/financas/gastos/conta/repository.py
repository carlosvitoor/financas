"""Extratos da conta em PDF numa pasta: data/conta/<banco>/<banco>_AAAA-MM.pdf (ou _AAAA-MM-DD_a_AAAA-MM-DD.pdf).

Nome padrão, repetidos e envios: a regra comum de `financas.core.documents` (vale o emitido por último).
Períodos que se sobrepõem não duplicam: cada dia vem do extrato mais recente que o cobre.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from financas.core.documents import DocumentFolder, Kind
from financas.core.filecache import FileCache
from financas.gastos.conta.models import AccountStatement, Entry
from financas.gastos.conta.readers import READERS

STANDARD = re.compile(r"^[a-z0-9-]+_\d{4}-\d{2}(-\d{2}_a_\d{4}-\d{2}-\d{2})?\.pdf$")
KIND = Kind(
    "extrato",
    READERS,
    label=lambda s: s.label,
    parse=lambda path, _bank: READERS.read(path),
    issued=lambda s: s.issued,
)


@dataclass
class Loaded:
    statements: list[AccountStatement] = field(default_factory=list)  # do mais antigo para o mais novo
    entries: list[Entry] = field(default_factory=list)  # sem dias repetidos, em ordem de data
    problems: list[str] = field(default_factory=list)
    holder: str = ""
    future: list[Entry] = field(default_factory=list)  # lançamentos futuros anunciados no extrato mais recente


class AccountRepository:
    """Conector "extratos em PDF numa pasta" (contrato: `ports.AccountSource`)."""

    def __init__(self, root: Path, cache: FileCache[AccountStatement], since: date | None = None) -> None:
        self._folder = DocumentFolder(root, cache, KIND)
        self._since = since  # lançamentos de antes disso não contam

    def _cut(self, statement: AccountStatement) -> AccountStatement:
        """Extrato que começa antes do começo: passa a abrir no começo, com o saldo daquele dia."""
        if not self._since or statement.start >= self._since:
            return statement
        before = sum((e.amount for e in statement.entries if e.day < self._since), Decimal(0))
        opening = statement.opening + before if statement.opening is not None else None
        kept = [e for e in statement.entries if e.day >= self._since]
        return replace(statement, start=self._since, opening=opening, entries=kept)

    def _before_start(self, name: str) -> bool:
        """Extrato com nome padrão que termina antes do começo: nem abre o PDF."""
        if not self._since or not STANDARD.match(name):
            return False
        end = name.removesuffix(".pdf").split("_")[-1]
        return (end if len(end) == len("2026-01-31") else end + "-31") < self._since.isoformat()

    def load(self) -> Loaded:
        loaded = Loaded()
        scan = self._folder.scan(self._before_start)
        loaded.problems.extend(scan.problems)
        found = [statement for _, statement in scan.documents]
        # cada dia vem do extrato emitido por último que o cobre
        claimed: set[date] = set()
        newest_first = sorted(found, key=lambda s: s.issued or datetime.min, reverse=True)
        for s in newest_first:
            days = {s.start + timedelta(n) for n in range((s.end - s.start).days + 1)}
            loaded.entries.extend(e for e in s.entries if e.day not in claimed)
            claimed |= days | {e.day for e in s.entries}  # lançamento de fora do período (ex.: fim de semana) também
            loaded.problems.extend(s.problems)
        if self._since:
            loaded.entries = [e for e in loaded.entries if e.day >= self._since]
            # extrato cortado no começo deixa de ser mês inteiro (não entra nas médias mensais)
            newest_first = [self._cut(s) for s in newest_first if s.end >= self._since]
        loaded.entries.sort(key=lambda e: e.day)
        unique = {}
        for s in newest_first:
            unique.setdefault((s.start, s.end), s)
        loaded.statements = sorted(unique.values(), key=lambda s: s.start)
        loaded.holder = newest_first[0].holder if newest_first else ""
        if newest_first:
            last_day = max(st.end for st in newest_first)
            loaded.future = [e for e in newest_first[0].future if e.day > last_day]
        return loaded

    def add(self, content: bytes) -> tuple[AccountStatement, bool]:
        """Recebe o PDF do extrato, descobre o banco pelo conteúdo e grava com o nome padrão."""
        return self._folder.add(content)
