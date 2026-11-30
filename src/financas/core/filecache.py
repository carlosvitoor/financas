"""Cache de arquivos já interpretados, invalidado por mtime e tamanho.

Com `folder`, o resultado também fica salvo em disco (data/processado/cache/...): ao abrir o
sistema de novo, cada PDF só é lido outra vez se o arquivo mudou ou se o código do sistema mudou.
"""

from __future__ import annotations

import hashlib
import logging
import os
import pickle
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Generic, TypeVar

T = TypeVar("T")
log = logging.getLogger(__name__)


# O que decide o resultado de ler um arquivo: os leitores, os modelos que eles devolvem e estes utilitários.
# Mudar uma tela ou uma regra de cálculo não muda a leitura, então não joga fora o cache dos PDFs.
READER_CORE = ("core/readers.py", "core/money.py", "core/errors.py", "core/filecache.py")


def _affects_reading(rel: Path) -> bool:
    return "readers" in rel.parts or rel.name == "models.py" or rel.as_posix() in READER_CORE


@lru_cache(maxsize=1)
def code_version() -> str:
    """Muda quando o código que lê os arquivos muda: um leitor corrigido não usa cache velho."""
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha1(usedforsecurity=False)
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root)
        if "__pycache__" in rel.parts or not _affects_reading(rel):
            continue
        digest.update(rel.as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


class FileCache(Generic[T]):
    """Evita reler e reinterpretar um arquivo que não mudou."""

    def __init__(self, folder: Path | None = None) -> None:
        self._entries: dict[Path, tuple[tuple[int, int], T]] = {}
        self._folder = folder / code_version() if folder else None
        if folder and folder.is_dir():
            import shutil

            for old in folder.iterdir():  # cache de versões antigas do sistema não serve mais
                if old.is_dir() and old != self._folder:
                    shutil.rmtree(old, ignore_errors=True)

    def get(self, path: Path, loader: Callable[[Path], T]) -> T:
        stat = path.stat()
        signature = (stat.st_mtime_ns, stat.st_size)
        cached = self._entries.get(path)
        if cached and cached[0] == signature:
            return cached[1]
        disk = self._disk_path(path, signature)
        value = self._read(disk) if disk else None
        if value is None:
            value = loader(path)
            if disk:
                self._write(disk, value)
        self._entries[path] = (signature, value)
        return value

    def _disk_path(self, path: Path, signature: tuple[int, int]) -> Path | None:
        if self._folder is None:
            return None
        key = hashlib.sha1(
            f"{path.resolve()}|{signature[0]}|{signature[1]}".encode(), usedforsecurity=False
        ).hexdigest()
        return self._folder / f"{key}.pkl"

    @staticmethod
    def _read(disk: Path):
        try:
            with disk.open("rb") as fh:
                return pickle.load(fh)  # noqa: S301 - arquivo gerado por este próprio sistema, na pasta local
        except FileNotFoundError:
            return None
        except Exception:  # cache corrompido ou de outra versão: lê o PDF de novo
            log.debug("cache inválido: %s", disk)
            return None

    @staticmethod
    def _write(disk: Path, value) -> None:
        try:
            disk.parent.mkdir(parents=True, exist_ok=True)
            temp = disk.with_suffix(f".{os.getpid()}.tmp")
            with temp.open("wb") as fh:
                pickle.dump(value, fh, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(temp, disk)
        except Exception:  # sem permissão, disco cheio...: segue só com o cache em memória
            log.debug("não consegui salvar o cache: %s", disk)
