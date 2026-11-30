"""Leitores de holerite: um arquivo por empresa/sistema de folha, com `READER = Reader(...)`.

Mudou de emprego? Crie um arquivo aqui (copie recibo_portal_rh.py como modelo) que devolva `Payslip`;
os holerites antigos continuam sendo lidos pelo leitor antigo.
"""

from __future__ import annotations

from pathlib import Path

from financas.core.readers import Readers


def first_page(path: Path) -> str:
    from pypdf import PdfReader  # noqa: PLC0415 - biblioteca pesada: só carrega quando há arquivo para ler

    pages = PdfReader(str(path)).pages
    return (pages[0].extract_text() or "") if pages else ""


READERS = Readers("holerite", __name__, sample=first_page)
