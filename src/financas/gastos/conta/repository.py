"""Pastas de extratos: data/conta/<banco>/<banco>_AAAA-MM.pdf (ou _AAAA-MM-DD_a_AAAA-MM-DD.pdf).

Arquivos soltos (ex.: document.pdf) são renomeados para o padrão na leitura. Se o mesmo período
chegar duas vezes, vale o extrato emitido por último; o outro vira .anterior.pdf.bak.
Períodos que se sobrepõem não duplicam: cada dia vem do extrato mais recente que o cobre.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from financas.core.errors import InvalidFileError
from financas.core.filecache import FileCache
from financas.gastos.conta.models import AccountStatement, Entry
from financas.gastos.conta.readers import READERS

STANDARD = re.compile(r"^[a-z0-9-]+_\d{4}-\d{2}(-\d{2}_a_\d{4}-\d{2}-\d{2})?\.pdf$")
_LOCK = threading.Lock()


@dataclass
class Loaded:
    statements: list[AccountStatement] = field(default_factory=list)  # do mais antigo para o mais novo
    entries: list[Entry] = field(default_factory=list)  # sem dias repetidos, em ordem de data
    problems: list[str] = field(default_factory=list)
    holder: str = ""
    future: list[Entry] = field(default_factory=list)  # lançamentos futuros anunciados no extrato mais recente


class AccountRepository:
    def __init__(self, root: Path, cache: FileCache[AccountStatement], since: date | None = None) -> None:
        self._root = root
        self._cache = cache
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
        if not self._root.is_dir():
            return loaded
        found: list[AccountStatement] = []
        with _LOCK:
            for folder in sorted(p for p in self._root.iterdir() if p.is_dir()):
                for pdf in sorted(folder.glob("*.pdf")):
                    if pdf.name.startswith("~$") or not pdf.exists() or self._before_start(pdf.name):
                        continue  # temporário, já renomeado nesta leitura ou de antes do começo
                    try:
                        statement = self._cache.get(pdf, READERS.read)
                    except PermissionError:
                        loaded.problems.append(f"{pdf.name} está aberto em outro programa. Feche e atualize.")
                        continue
                    except Exception as error:
                        loaded.problems.append(f"{folder.name}/{pdf.name}: não consegui ler ({error}).")
                        continue
                    kept = self._standardize(pdf, folder.name, statement, loaded)
                    if kept:
                        found.append(statement)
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

    def _standardize(self, pdf: Path, bank: str, statement: AccountStatement, loaded: Loaded) -> bool:
        """Renomeia para o padrão. Devolve False se o arquivo virou cópia antiga (não conta)."""
        target = pdf.with_name(f"{bank}_{statement.label}.pdf")
        if pdf.name == target.name:
            return True
        if target.exists():
            if _sha(target) == _sha(pdf):
                pdf.unlink()
                return False
            current = self._cache.get(target, READERS.read)
            older, newer = (
                (target, pdf)
                if (current.issued or datetime.min) <= (statement.issued or datetime.min)
                else (pdf, target)
            )
            backup = older.with_name(f"{bank}_{statement.label}.anterior.pdf.bak")
            try:
                os.replace(older, backup)
                if newer is pdf:
                    os.replace(pdf, target)
                    statement.file_name = target.name
            except OSError:
                loaded.problems.append(f"{pdf.name}: mesmo período de {target.name}; feche os arquivos e atualize.")
                return False
            return newer is pdf
        if STANDARD.match(pdf.name):
            return True
        try:
            os.replace(pdf, target)
            statement.file_name = target.name
        except OSError:
            pass  # aberto em outro programa: tenta de novo na próxima leitura
        return True

    def add(self, content: bytes) -> tuple[AccountStatement, bool]:
        """Recebe o PDF do extrato, descobre o banco pelo conteúdo e grava com o nome padrão."""
        if not content.startswith(b"%PDF"):
            raise InvalidFileError("Envie o extrato em PDF.")
        self._root.mkdir(parents=True, exist_ok=True)
        temp = self._root / f"~$envio-{uuid.uuid4().hex}.pdf"
        temp.write_bytes(content)
        try:
            try:
                reader = READERS.identify(temp)
            except Exception:
                raise InvalidFileError("Não consegui ler o PDF.") from None
            reader = reader or READERS.require(temp)  # mensagem com os bancos que já sei ler
            statement = reader.parse(temp)
            folder = self._root / reader.id
            folder.mkdir(exist_ok=True)
            target = folder / f"{reader.id}_{statement.label}.pdf"
            replaced = target.exists()
            with _LOCK:
                if replaced and _sha(target) != hashlib.sha256(content).hexdigest():
                    os.replace(target, target.with_name(f"{reader.id}_{statement.label}.anterior.pdf.bak"))
                os.replace(temp, target)
            statement.file_name = target.name
            return statement, replaced
        finally:
            temp.unlink(missing_ok=True)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
