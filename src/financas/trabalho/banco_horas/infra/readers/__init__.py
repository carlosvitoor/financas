"""Leitores de espelho de ponto: um arquivo por formato, com `READER = Reader(...)`."""

from __future__ import annotations

from pathlib import Path

from financas.core.readers import Readers


def header_cells(path: Path) -> str:
    """Texto das primeiras linhas de cada aba (onde fica o cabeçalho)."""
    from openpyxl import load_workbook  # noqa: PLC0415 - biblioteca pesada: só carrega quando há arquivo para ler

    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        cells = []
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(values_only=True, max_row=40):
                cells += [c.strip() for c in row if isinstance(c, str)]
        return "\n".join(cells)
    finally:
        workbook.close()


READERS = Readers("espelho de ponto", __name__, sample=header_cells)
