"""Leitores de extrato de conta corrente: um arquivo por banco, com `READER = Reader(...)`."""

from financas.core.readers import Readers, pdf_text

READERS = Readers("extrato de conta corrente", __name__, sample=lambda path: pdf_text(path, 1))
