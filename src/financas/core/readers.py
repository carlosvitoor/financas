"""Leitores plugáveis de documentos (holerite, ponto, extrato, fatura).

Cada tipo de documento tem um registro (`Readers`) que descobre sozinho os leitores do seu pacote:
todo arquivo em `<pacote>/` que define `READER = Reader(...)` passa a valer. Para ler um documento
novo (outra empresa, outro banco) basta criar um arquivo ali, com um PDF de exemplo nos testes; nada
mais no sistema muda. Cada documento é lido pelo leitor que se reconhece nele (`detects`), então
os arquivos antigos continuam com o leitor antigo.
"""
from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, TypeVar

from .errors import InvalidFileError

T = TypeVar("T")


@dataclass(frozen=True)
class Reader(Generic[T]):
    id: str                                  # identificador estável (nome da pasta/arquivo), ex.: "itau"
    name: str                                # para exibir, ex.: "Itaú"
    detects: Callable[[str], bool]           # True se a amostra (texto do documento) é deste leitor
    parse: Callable[..., T]                  # caminho do arquivo (+ argumentos do tipo) -> modelo
    meta: Mapping[str, Any] = field(default_factory=dict)   # o que o resto do sistema precisa saber do emissor


def pdf_text(path: Path, pages: int | None = None) -> str:
    """Texto das primeiras `pages` páginas (todas se None)."""
    import pdfplumber

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    with pdfplumber.open(path) as pdf:
        chosen = pdf.pages if pages is None else pdf.pages[:pages]
        return "\n".join(page.extract_text() or "" for page in chosen)


class Readers(Generic[T]):
    """Registro dos leitores de um tipo de documento."""

    def __init__(self, what: str, package: str, sample: Callable[[Path], str] = pdf_text) -> None:
        self.what = what              # "fatura de cartão", "holerite"...
        self._package = package
        self._sample = sample
        self._readers: list[Reader[T]] | None = None

    def all(self) -> list[Reader[T]]:
        if self._readers is None:
            found = []
            for info in pkgutil.iter_modules(importlib.import_module(self._package).__path__):
                module = importlib.import_module(f"{self._package}.{info.name}")
                if isinstance(getattr(module, "READER", None), Reader):
                    found.append(module.READER)
            self._readers = sorted(found, key=lambda r: r.id)
        return self._readers

    def get(self, reader_id: str) -> Reader[T] | None:
        return next((r for r in self.all() if r.id == reader_id), None)

    def find(self, sample: str) -> Reader[T] | None:
        return next((r for r in self.all() if r.detects(sample)), None)

    def identify(self, path: Path) -> Reader[T] | None:
        return self.find(self._sample(path))

    def require(self, path: Path) -> Reader[T]:
        reader = self.identify(path)
        if reader is None:
            known = ", ".join(r.name for r in self.all()) or "nenhum"
            raise InvalidFileError(
                f"Não reconheci este arquivo como {self.what}. Hoje sei ler: {known}. "
                f"Para outro modelo, é só criar um leitor em {self._package.replace('.', '/')}/."
            )
        return reader

    def read(self, path: Path, **kwargs) -> T:
        """Escolhe o leitor pelo conteúdo e lê."""
        return self.require(path).parse(path, **kwargs)

    def read_if_known(self, path: Path, **kwargs) -> T | None:
        """Como `read`, mas devolve None se nenhum leitor reconhece (ex.: outro PDF na pasta)."""
        reader = self.identify(path)
        return reader.parse(path, **kwargs) if reader else None
