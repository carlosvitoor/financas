"""Pasta de documentos (extratos, faturas...): uma regra só para nome, repetidos e envios.

Organização: <raiz>/<emissor>/<emissor>_<rótulo><ext>, onde o emissor é o leitor que reconheceu o documento
(itau, nubank...) e o rótulo vem do próprio documento (mês, período). Para todo tipo de documento:

- Arquivo solto ou com nome de banco ("document.pdf", "Fatura_Itau_...pdf") é renomeado para o padrão.
- Cópia idêntica de um que já existe é apagada.
- Dois documentos diferentes para o mesmo rótulo: fica só o emitido por último (data de emissão do documento;
  sem ela, o arquivo mais novo); o outro é apagado. Versão antiga não é guardada.
- Envio pela tela: o conteúdo diz o emissor e o rótulo; um documento do mesmo rótulo é substituído.
- Arquivo aberto em outro programa ou que não dá para ler vira um aviso, não um erro.
"""

from __future__ import annotations

import hashlib
import os
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Generic, TypeVar

from financas.core.errors import InvalidFileError
from financas.core.filecache import FileCache
from financas.core.readers import Readers

T = TypeVar("T")
_LOCKS: dict[Path, threading.Lock] = {}
_GUARD = threading.Lock()


def _lock(root: Path) -> threading.Lock:
    with _GUARD:
        return _LOCKS.setdefault(root.resolve(), threading.Lock())


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass
class Scan(Generic[T]):
    documents: list[tuple[str, T]] = field(default_factory=list)  # (emissor, documento), um por arquivo padrão
    problems: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Kind(Generic[T]):
    """O que muda de um tipo de documento para outro."""

    what: str  # "extrato", "fatura" (para as mensagens)
    readers: Readers[T]
    label: Callable[[T], str]  # rótulo do nome padrão (mês, período)
    parse: Callable[[Path, str], T]  # (arquivo, emissor) -> documento
    issued: Callable[[T], datetime | None] = lambda _doc: None  # data de emissão, se o documento traz
    ext: str = ".pdf"
    magic: bytes = b"%PDF"


class DocumentFolder(Generic[T]):
    def __init__(self, root: Path, cache: FileCache[T], kind: Kind[T]) -> None:
        self.root = root
        self._cache = cache
        self._kind = kind

    def issuers(self) -> list[str]:
        """Emissores com algum documento na pasta."""
        if not self.root.is_dir():
            return []
        return sorted(p.name for p in self.root.iterdir() if p.is_dir() and any(p.glob(f"*{self._kind.ext}")))

    def scan(self, skip: Callable[[str], bool] = lambda _name: False) -> Scan[T]:
        """Lê todos os documentos (padronizando nomes e repetidos). `skip(nome)`: pula sem abrir."""
        out: Scan[T] = Scan()
        if not self.root.is_dir():
            return out
        with _lock(self.root):
            for folder in sorted(p for p in self.root.iterdir() if p.is_dir()):
                kept: dict[Path, T] = {}
                for path in sorted(folder.glob(f"*{self._kind.ext}")):
                    if path.name.startswith("~$") or not path.exists() or skip(path.name):
                        continue  # temporário, já renomeado nesta leitura ou fora do período
                    doc = self._read(path, folder.name, out.problems)
                    if doc is None:
                        continue
                    final = self._standardize(path, folder.name, doc, out.problems)
                    if final is not None:
                        kept[final] = doc  # o mais novo para o mesmo nome padrão fica
                out.documents.extend((folder.name, d) for _, d in sorted(kept.items()))
        return out

    def _read(self, path: Path, issuer: str, problems: list[str]) -> T | None:
        try:
            return self._cache.get(path, lambda p: self._kind.parse(p, issuer))
        except PermissionError:
            problems.append(f"{path.name} está aberto em outro programa. Feche e atualize.")
        except Exception as error:  # documento de outro emissor, corrompido etc.
            problems.append(f"{issuer}/{path.name}: não consegui ler ({error}).")
        return None

    def _target(self, folder: Path, issuer: str, doc: T) -> Path:
        return folder / f"{issuer}_{self._kind.label(doc)}{self._kind.ext}"

    def _when(self, path: Path, doc: T) -> datetime:
        return self._kind.issued(doc) or datetime.fromtimestamp(path.stat().st_mtime)

    def _standardize(self, path: Path, issuer: str, doc: T, problems: list[str]) -> Path | None:
        """Põe no nome padrão. Devolve o arquivo que vale para o rótulo, ou None se este não conta."""
        target = self._target(path.parent, issuer, doc)
        if path == target:
            return path
        try:
            kept = self._place(path, target, issuer, doc, problems)
        except OSError:
            problems.append(
                f"{path.name}: não consegui pôr no nome padrão ({target.name}); feche o arquivo e atualize."
            )
            return None
        if kept:
            _set_name(doc, target.name)
        return target if kept else None

    def _place(self, path: Path, target: Path, issuer: str, doc: T, problems: list[str]) -> bool:
        """Move para o nome padrão; com outro já lá, fica o emitido por último. True se este é o que vale."""
        if not target.exists():
            os.replace(path, target)
            return True
        if sha(target) == sha(path):
            path.unlink()  # cópia idêntica
            return False
        current = self._read(target, issuer, problems)
        if current is not None and self._when(target, current) >= self._when(path, doc):
            path.unlink()  # mais antigo que o que já está lá
            return False
        os.replace(path, target)  # o mais novo toma o lugar
        return True

    def add(self, content: bytes) -> tuple[T, bool]:
        """Recebe um documento pela tela: o conteúdo diz o emissor e o rótulo. (documento, substituiu um?)"""
        kind = self._kind
        if not content.startswith(kind.magic):
            raise InvalidFileError(f"Envie o {kind.what} em {kind.ext.removeprefix('.').upper()}.")
        self.root.mkdir(parents=True, exist_ok=True)
        temp = self.root / f"~$envio-{uuid.uuid4().hex}{kind.ext}"
        temp.write_bytes(content)
        try:
            try:
                reader = kind.readers.identify(temp)
            except Exception:
                raise InvalidFileError(f"Não consegui ler o {kind.what}.") from None
            reader = reader or kind.readers.require(temp)  # mensagem com os emissores que já sei ler
            doc = kind.parse(temp, reader.id)
            folder = self.root / reader.id
            folder.mkdir(exist_ok=True)
            target = self._target(folder, reader.id, doc)
            replaced = target.exists()
            with _lock(self.root):
                put_in_place(temp, target)
            _set_name(doc, target.name)
            return doc, replaced
        finally:
            temp.unlink(missing_ok=True)


def put_in_place(new: Path, target: Path) -> None:
    """Põe `new` no lugar de `target` de uma vez (quem lê nunca vê o arquivo pela metade); o antigo some."""
    os.replace(new, target)


def _set_name(doc, name: str) -> None:
    if hasattr(doc, "file_name"):
        doc.file_name = name
