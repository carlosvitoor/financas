"""Pastas de faturas: data/cartoes/<cartão>/<cartão>_AAAA-MM.pdf (mês do vencimento).

Arquivos soltos na pasta (ex.: Fatura_Itau_2026...pdf) são renomeados para o padrão na leitura.
Faturas enviadas pela tela vão para a pasta do banco reconhecido no PDF.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from financas.core.errors import InvalidFileError
from financas.core.filecache import FileCache
from financas.gastos.cartoes.models import Statement
from financas.gastos.cartoes.readers import READERS


def parse_statement(path: Path, card: str) -> Statement:
    """O leitor é escolhido pelo conteúdo do PDF; a pasta só diz de qual cartão é."""
    return READERS.read(path, card=card)


STANDARD = re.compile(r"^[a-z0-9-]+_\d{4}-\d{2}\.pdf$")
_LOCK = threading.Lock()


@dataclass
class Loaded:
    statements: list[Statement] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


class StatementRepository:
    def __init__(self, root: Path, cache: FileCache[Statement], since: date | None = None) -> None:
        self._root = root
        self._cache = cache
        self._since = since  # faturas que fecharam antes disso não contam

    def _before_start(self, name: str) -> bool:
        """Fatura com nome padrão vencida em mês anterior ao começo: nem abre o PDF."""
        return bool(self._since and STANDARD.match(name) and name[-11:-4] < f"{self._since:%Y-%m}")

    def _in_range(self, statement: Statement) -> bool:
        return self._since is None or (statement.closing or statement.due) >= self._since

    @property
    def root(self) -> Path:
        return self._root

    def load(self) -> Loaded:
        loaded = Loaded()
        if not self._root.is_dir():
            return loaded
        with _LOCK:
            for folder in sorted(p for p in self._root.iterdir() if p.is_dir()):
                for pdf in sorted(folder.glob("*.pdf")):
                    if pdf.name.startswith("~$") or self._before_start(pdf.name):
                        continue
                    try:
                        statement = self._cache.get(pdf, lambda p, card=folder.name: parse_statement(p, card))
                    except PermissionError:
                        loaded.problems.append(f"{pdf.name} está aberto em outro programa. Feche e atualize.")
                        continue
                    except Exception as error:  # PDF de outro banco, corrompido etc.
                        loaded.problems.append(f"{folder.name}/{pdf.name}: não consegui ler ({error}).")
                        continue
                    statement = self._standardize(pdf, statement, loaded)
                    loaded.problems.extend(statement.problems)
                    loaded.statements.append(statement)
        # a mesma fatura salva duas vezes conta uma vez só
        unique = {(s.card, s.competence): s for s in loaded.statements if self._in_range(s)}
        loaded.statements = sorted(unique.values(), key=lambda s: (s.due, s.card))
        return loaded

    def _standardize(self, pdf: Path, statement: Statement, loaded: Loaded) -> Statement:
        if STANDARD.match(pdf.name):
            return statement
        target = pdf.with_name(f"{pdf.parent.name}_{statement.competence}.pdf")
        if target.exists():
            if _sha(target) == _sha(pdf):
                pdf.unlink()  # cópia idêntica de uma fatura que já estava padronizada
            else:
                loaded.problems.append(f"{pdf.name}: já existe {target.name} com conteúdo diferente; deixei os dois.")
            return statement
        try:
            os.replace(pdf, target)
        except OSError:
            return statement  # aberto em outro programa: tenta de novo na próxima leitura
        statement.file_name = target.name
        return statement

    def add(self, content: bytes) -> tuple[Statement, bool]:
        """Recebe um PDF de fatura, descobre o banco e grava com o nome padrão.

        Devolve (fatura, substituiu_uma_existente).
        """
        if not content.startswith(b"%PDF"):
            raise InvalidFileError("Envie a fatura em PDF.")
        self._root.mkdir(parents=True, exist_ok=True)
        temp = self._root / f"~$envio-{uuid.uuid4().hex}.pdf"
        temp.write_bytes(content)
        try:
            try:
                reader = READERS.identify(temp)
            except Exception:
                raise InvalidFileError("Não consegui ler o PDF.") from None
            reader = reader or READERS.require(temp)  # mensagem com os bancos que já sei ler
            card = reader.id
            statement = reader.parse(temp, card=card)
            folder = self._root / card
            folder.mkdir(exist_ok=True)
            target = folder / f"{card}_{statement.competence}.pdf"
            replaced = target.exists()
            with _LOCK:
                if replaced and _sha(target) != hashlib.sha256(content).hexdigest():
                    os.replace(target, target.with_name(target.stem + ".anterior.pdf.bak"))
                os.replace(temp, target)
            statement.file_name = target.name
            return statement, replaced
        finally:
            temp.unlink(missing_ok=True)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
