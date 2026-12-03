"""Extrato de coparticipação médica (PDF na pasta dos holerites): quanto será descontado no salário.

O PDF traz o mês de uso ("11/2026") e o total; o desconto sai na folha do mês seguinte.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pdfplumber

from financas.core.money import parse_money
from financas.core.sources import FolderSource

MARK = "coparticipa"  # no nome do arquivo ou no texto
COMPETENCE = re.compile(r"\b(\d{2})/(\d{4})\b")
TOTAL = re.compile(r"Total\s+(?:R\$\s*)?([\d.]+,\d{2})", re.IGNORECASE)


@dataclass(frozen=True)
class Copay:
    competence: str  # mês de uso, "AAAA-MM"
    total: Decimal
    file_name: str


def read_copay(path: Path) -> Copay | None:
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    if MARK not in text.casefold():
        return None
    month = COMPETENCE.search(text)
    total = TOTAL.search(text)
    if not month or not total:
        return None
    return Copay(f"{month.group(2)}-{month.group(1)}", parse_money(total.group(1)), path.name)


def copays(source: FolderSource) -> list[Copay]:
    """Os extratos de coparticipação da pasta (só os arquivos com "coparticipa" no nome são abertos)."""
    if not source.exists():
        return []
    found = [read_copay(f.path) for f in source.files() if MARK in f.name.casefold()]
    return sorted((c for c in found if c), key=lambda c: c.competence)
