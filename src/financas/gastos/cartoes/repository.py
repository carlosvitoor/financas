"""Faturas em PDF numa pasta: data/cartoes/<cartão>/<cartão>_AAAA-MM.pdf (mês do vencimento).

Nome padrão, repetidos e envios: a regra comum de `financas.core.documents`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from financas.core.documents import DocumentFolder, Kind
from financas.core.filecache import FileCache
from financas.gastos.cartoes.models import Statement
from financas.gastos.cartoes.readers import READERS


def parse_statement(path: Path, card: str) -> Statement:
    """O leitor é escolhido pelo conteúdo do PDF; a pasta só diz de qual cartão é."""
    return READERS.read(path, card=card)


STANDARD = re.compile(r"^[a-z0-9-]+_\d{4}-\d{2}\.pdf$")
KIND = Kind("fatura", READERS, label=lambda s: s.competence, parse=parse_statement)


@dataclass
class Loaded:
    statements: list[Statement] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


class StatementRepository:
    """Conector "faturas em PDF numa pasta" (contrato: `ports.CardSource`)."""

    def __init__(
        self,
        root: Path,
        cache: FileCache[Statement],
        since: date | None = None,
        paid_off: dict[str, date] | None = None,
    ) -> None:
        self._folder = DocumentFolder(root, cache, KIND)
        self._since = since  # faturas que fecharam antes disso não contam
        self._paid_off = paid_off or {}  # cartão -> dia em que todas as parcelas foram antecipadas

    def _before_start(self, name: str) -> bool:
        """Fatura com nome padrão vencida em mês anterior ao começo: nem abre o PDF."""
        return bool(self._since and STANDARD.match(name) and name[-11:-4] < f"{self._since:%Y-%m}")

    def _in_range(self, statement: Statement) -> bool:
        return self._since is None or (statement.closing or statement.due) >= self._since

    def cards(self) -> list[str]:
        """Cartões com fatura na pasta."""
        return self._folder.issuers()

    def load(self) -> Loaded:
        loaded = Loaded()
        scan = self._folder.scan(self._before_start)
        loaded.problems.extend(scan.problems)
        for _, statement in scan.documents:
            loaded.problems.extend(statement.problems)
            loaded.statements.append(statement)
        # a mesma fatura em dois arquivos conta uma vez só
        unique = {(s.card, s.competence): s for s in loaded.statements if self._in_range(s)}
        loaded.statements = sorted((self._mark_paid(s) for s in unique.values()), key=lambda s: (s.due, s.card))
        return loaded

    def _mark_paid(self, statement: Statement) -> Statement:
        """Compras parceladas feitas até o dia da quitação do cartão: as próximas parcelas já foram pagas."""
        day = self._paid_off.get(statement.card)
        if day is None or not any(t.installment and t.day <= day for t in statement.transactions):
            return statement
        txns = [replace(t, prepaid=True) if t.installment and t.day <= day else t for t in statement.transactions]
        return replace(statement, transactions=txns)

    def add(self, content: bytes) -> tuple[Statement, bool]:
        """Recebe um PDF de fatura, descobre o banco e grava com o nome padrão. (fatura, substituiu uma?)"""
        return self._folder.add(content)
