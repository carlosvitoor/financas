"""Repositório de holerites: pasta de PDFs -> lista de `Payslip`.

O tipo de cada documento (folha, adiantamento, 13º, PLR, férias) vem do conteúdo do PDF,
não do nome do arquivo.
"""

from __future__ import annotations

from datetime import date

from financas.core.filecache import FileCache
from financas.core.sources import FolderSource, SourceFile
from financas.trabalho.holerites.models import Payslip, PayslipKind
from financas.trabalho.holerites.readers import READERS


class PayslipRepository:
    def __init__(self, source: FolderSource, cache: FileCache[Payslip | None], since: date | None = None) -> None:
        self._source = source
        self._cache = cache
        self._since = since  # recibos pagos antes disso não contam

    def _read(self, file: SourceFile) -> Payslip | None:
        payslip = self._cache.get(file.path, READERS.read_if_known)
        if payslip is None or self._since is None:
            return payslip
        if payslip.paid_on:
            return payslip if payslip.paid_on >= self._since else None
        return payslip if payslip.competence >= f"{self._since:%Y-%m}" else None

    @property
    def source(self) -> FolderSource:
        return self._source

    def documents(self) -> list[Payslip]:
        """Todos os recibos da pasta, sem repetir o mesmo recibo salvo em dois arquivos."""
        unique: dict[tuple, Payslip] = {}
        for file in self._source.files():
            payslip = self._read(file)
            if payslip:
                key = (payslip.kind, payslip.competence, payslip.paid_on, payslip.net, payslip.gross_total)
                unique[key] = payslip
        return sorted(unique.values(), key=lambda p: (p.paid_on or date.min, p.competence, p.kind.value))

    def all(self) -> tuple[list[Payslip], list[SourceFile]]:
        """Folhas mensais por competência (o arquivo mais recente vence) e os arquivos lidos."""
        by_competence: dict[str, Payslip] = {}
        used: list[SourceFile] = []
        for file in self._source.files():
            payslip = self._read(file)
            if payslip and payslip.kind is PayslipKind.FOLHA:
                by_competence[payslip.competence] = payslip
                used.append(file)
        return [by_competence[k] for k in sorted(by_competence)], used
