"""Fontes de dados baseadas em pastas: você solta o arquivo e o sistema lê."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from financas.core.errors import SourceUnavailableError


@dataclass(frozen=True)
class SourceFile:
    path: Path
    modified: datetime
    size: int

    @property
    def name(self) -> str:
        return self.path.name


class FolderSource:
    """Lista, de forma recursiva, os arquivos de uma pasta (local ou de rede)."""

    def __init__(
        self,
        root: Path,
        extensions: Sequence[str],
        accept: Callable[[Path], bool] | None = None,
    ) -> None:
        self._root = root
        self._extensions = tuple(e.lower() for e in extensions)
        self._accept = accept

    @property
    def root(self) -> Path:
        return self._root

    def exists(self) -> bool:
        return self._root.is_dir()

    def files(self) -> list[SourceFile]:
        """Arquivos aceitos, do mais antigo para o mais recente."""
        if not self.exists():
            raise SourceUnavailableError(
                f"Pasta não encontrada ou sem acesso: {self._root}. "
                "Confira o caminho em config/settings.json e se a unidade de rede está conectada."
            )
        found: list[SourceFile] = []
        for path in self._root.rglob("*"):
            if not path.is_file() or path.name.startswith("~$"):
                continue
            if path.suffix.lower() not in self._extensions:
                continue
            if self._accept and not self._accept(path):
                continue
            stat = path.stat()
            found.append(SourceFile(path, datetime.fromtimestamp(stat.st_mtime), stat.st_size))
        return sorted(found, key=lambda f: (f.modified, f.name))
