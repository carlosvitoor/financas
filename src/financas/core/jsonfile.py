"""Arquivo JSON do que você informa ou decide (data/...): um jeito só de ler e gravar.

Gravação atômica (escreve num temporário e troca), com trava: quem lê nunca vê um arquivo pela metade e
duas gravações ao mesmo tempo não se misturam. Arquivo ausente ou ilegível = o padrão.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

_LOCKS: dict[Path, threading.RLock] = {}
_GUARD = threading.Lock()


def _lock(path: Path) -> threading.RLock:
    key = path.resolve()
    with _GUARD:
        return _LOCKS.setdefault(key, threading.RLock())


class JsonFile:
    def __init__(self, path: Path, indent: int = 1) -> None:
        self.path = path
        self._indent = indent

    def exists(self) -> bool:
        return self.path.exists()

    def read(self, default: Any = None) -> Any:
        """O conteúdo; `default` (uma cópia nova a cada leitura) se não existe ou não dá para ler."""
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
            return default() if callable(default) else default

    def write(self, data: Any) -> None:
        with _lock(self.path):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_name(f"{self.path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=self._indent, default=str), encoding="utf-8")
            os.replace(temp, self.path)

    def update(self, change: Callable[[Any], Any], default: Any = None) -> Any:
        """Lê, muda e grava sem que outra gravação entre no meio. Devolve o que gravou."""
        with _lock(self.path):
            data = change(self.read(default))
            self.write(data)
            return data
