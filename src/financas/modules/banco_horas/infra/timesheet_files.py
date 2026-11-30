"""Nomes padronizados para os arquivos de ponto: ponto_AAAA-MM-DD_a_AAAA-MM-DD.xlsx.

O nome vem das datas dentro da planilha (primeiro e último dia), não do nome original.
Se já existe outro arquivo com o mesmo período, o novo ganha um sufixo (_2, _3...).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from datetime import date
from pathlib import Path

STANDARD_NAME = re.compile(r"^ponto_\d{4}-\d{2}-\d{2}_a_\d{4}-\d{2}-\d{2}(_\d+)?\.xlsx$", re.I)
# FolderSource ignora nomes que começam com "~$": o envio só aparece na pasta depois de validado.
UPLOAD_PREFIX = "~$envio-"


def is_standard(name: str) -> bool:
    return bool(STANDARD_NAME.match(name))


def standard_stem(days: Iterable[date]) -> str:
    days = list(days)
    return f"ponto_{min(days).isoformat()}_a_{max(days).isoformat()}"


def free_path(folder: Path, stem: str) -> Path:
    """Primeiro nome livre para o período: stem.xlsx, stem_2.xlsx, stem_3.xlsx..."""
    candidate, number = folder / f"{stem}.xlsx", 2
    while candidate.exists():
        candidate, number = folder / f"{stem}_{number}.xlsx", number + 1
    return candidate


def find_identical(path: Path, folder: Path, stem: str) -> Path | None:
    """Arquivo padronizado do mesmo período com conteúdo idêntico a `path`, se houver."""
    size, digest = path.stat().st_size, None
    for other in sorted(folder.glob(f"{stem}*.xlsx")):
        if other == path or not is_standard(other.name) or other.stat().st_size != size:
            continue
        digest = digest or _sha256(path)
        if _sha256(other) == digest:
            return other
    return None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
