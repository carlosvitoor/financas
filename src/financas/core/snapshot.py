"""Versão dos seus dados: muda quando qualquer arquivo de entrada ou decisão sua muda (ou o dia vira).

Tudo que o sistema mostra é função dos arquivos em data/ (e de hoje). Então uma resposta calculada
continua certa enquanto esta versão não mudar: dá para guardá-la e devolver na hora.
Ler a data de modificação de algumas centenas de arquivos leva poucos milissegundos.
"""

from __future__ import annotations

import hashlib
import os
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
from pathlib import Path
from typing import Any

DERIVED = {"cache"}  # data/processado/cache: só acelera a leitura, não muda resultado


def _walk(root: Path, digest) -> None:
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name)
    except (FileNotFoundError, NotADirectoryError, PermissionError, OSError):
        digest.update(f"{root}|ausente".encode())
        return
    for entry in entries:
        if entry.is_dir(follow_symlinks=False):
            if entry.name not in DERIVED and not entry.name.startswith("."):
                _walk(Path(entry.path), digest)
            continue
        if entry.name.endswith(".tmp"):
            continue
        st = entry.stat()
        digest.update(f"{entry.path}|{st.st_mtime_ns}|{st.st_size}".encode())


def data_version(paths: Iterable[Path], today: date | None = None) -> str:
    """Impressão digital das pastas e arquivos (caminho, modificação, tamanho) + o dia de hoje."""
    digest = hashlib.sha1((today or date.today()).isoformat().encode(), usedforsecurity=False)
    for path in sorted({Path(p) for p in paths}):
        if path.is_file():
            st = path.stat()
            digest.update(f"{path}|{st.st_mtime_ns}|{st.st_size}".encode())
        else:
            _walk(path, digest)
    return digest.hexdigest()


def watched_paths(settings) -> list[Path]:
    s = settings.sources
    return [
        s.timesheets,
        s.payslips,
        s.processed,
        s.mercado_livre,
        s.cartoes,
        s.conta,
        s.revenda,
        s.processed.parent / "categorias.json",
        *([settings.config_path] if getattr(settings, "config_path", None) else []),
    ]


_CURRENT: ContextVar[str | None] = ContextVar("data_version", default=None)


@contextmanager
def reading(version: str) -> Iterator[None]:
    """Durante uma leitura (uma requisição), os dados estão nesta versão: o que for calculado pode ser reusado."""
    token = _CURRENT.set(version)
    try:
        yield
    finally:
        _CURRENT.reset(token)


def current_version() -> str | None:
    return _CURRENT.get()


def remembered(name: str):
    """`f(ctx, today)` calculado uma vez por versão dos dados (todas as telas recebem o mesmo resultado).
    Sem contexto de verdade (testes com ctx falso), calcula sempre."""

    def wrap(fn):
        def run(ctx, today):
            memo = getattr(ctx, "memo", None)
            return memo(f"{name}:{today}", lambda: fn(ctx, today)) if callable(memo) else fn(ctx, today)

        run.__doc__, run.__name__, run.__wrapped__ = fn.__doc__, fn.__name__, fn
        return run

    return wrap


class VersionedCache:
    """Guarda resultados por chave enquanto a versão dos dados for a mesma. Troca de versão = limpa tudo."""

    def __init__(self, max_items: int = 256) -> None:
        self._version: str | None = None
        self._items: OrderedDict[str, Any] = OrderedDict()
        self._lock = threading.Lock()
        self._max = max_items

    def get(self, version: str, key: str) -> Any | None:
        with self._lock:
            if version != self._version:
                self._version, self._items = version, OrderedDict()
                return None
            value = self._items.get(key)
            if value is not None:
                self._items.move_to_end(key)
            return value

    def put(self, version: str, key: str, value: Any) -> None:
        with self._lock:
            if version != self._version:
                return  # os dados mudaram enquanto calculava: não guarda resultado velho
            self._items[key] = value
            while len(self._items) > self._max:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._version, self._items = None, OrderedDict()

    def compute(self, version: str, key: str, make: Callable[[], Any]) -> Any:
        hit = self.get(version, key)
        if hit is None:
            hit = make()
            self.put(version, key, hit)
        return hit
