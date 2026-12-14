"""Processa os arquivos da pasta de entrada e empilha os dias no espaço processado."""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import date

from financas.core.documents import put_in_place
from financas.core.errors import InvalidFileError, SourceUnavailableError
from financas.core.filecache import FileCache
from financas.core.sources import FolderSource, SourceFile
from financas.trabalho.banco_horas.domain.ledger import DayChange, MergeKind, StoredDay, merge_day
from financas.trabalho.banco_horas.domain.models import DayRecord
from financas.trabalho.banco_horas.domain.periods import cycle_of
from financas.trabalho.banco_horas.domain.rules import BankRules
from financas.trabalho.banco_horas.infra.readers import READERS
from financas.trabalho.banco_horas.infra.timesheet_files import (
    UPLOAD_PREFIX,
    find_identical,
    free_path,
    is_standard,
    standard_stem,
)
from financas.trabalho.banco_horas.infra.timesheet_store import CycleLedger, TimesheetStore


@dataclass(frozen=True)
class FileIngestion:
    name: str
    modified: str
    days_read: int
    applied: int  # dias gravados nesta passada (novos ou atualizados)
    in_use: int  # dias hoje guardados com este arquivo como origem
    ignored: int  # dias diferentes que não foram aplicados


@dataclass(frozen=True)
class IngestionReport:
    files: list[FileIngestion] = field(default_factory=list)
    conflicts: list[DayChange] = field(default_factory=list)  # ciclo fechado: versão nova ignorada
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AddedTimesheet:
    name: str  # nome padronizado com que o arquivo ficou na pasta
    first_day: date
    last_day: date
    days: int
    duplicate: bool  # conteúdo idêntico a um arquivo que já estava na pasta: não foi gravado de novo


class TimesheetIngestor:
    def __init__(
        self, source: FolderSource, cache: FileCache[dict[date, DayRecord]], store: TimesheetStore, rules: BankRules
    ) -> None:
        self._source = source
        self._cache = cache
        self._store = store
        self._rules = rules
        self._lock = threading.Lock()  # a tela atualiza sozinha: evita duas leituras renomeando ao mesmo tempo

    def ingest(self) -> tuple[list[CycleLedger], IngestionReport]:
        with self._lock:
            return self._ingest()

    def add_file(self, content: bytes) -> AddedTimesheet:
        """Valida um espelho enviado e grava na pasta de entrada já com o nome padronizado."""
        with self._lock:
            root = self._source.root
            if not self._source.exists():
                raise SourceUnavailableError(f"Pasta de ponto não encontrada ou sem acesso: {root}.")
            temp = root / f"{UPLOAD_PREFIX}{uuid.uuid4().hex}.xlsx"
            temp.write_bytes(content)
            try:
                try:
                    days = READERS.read_if_known(temp) or {}
                except Exception:  # zip corrompido, outro formato com extensão .xlsx etc.
                    days = {}
                if not days:
                    raise InvalidFileError(
                        "Não reconheci o arquivo como espelho de ponto. Envie o .xlsx do Espelho de Ponto do portal "
                        'ou o relatório PES (com a coluna "Entrada").'
                    )
                stem = standard_stem(days)
                identical = find_identical(temp, root, stem)
                target = identical or free_path(root, stem)
                if not identical:
                    put_in_place(temp, target)
                return AddedTimesheet(target.name, min(days), max(days), len(days), duplicate=identical is not None)
            finally:
                temp.unlink(missing_ok=True)

    def _ingest(self) -> tuple[list[CycleLedger], IngestionReport]:
        ledgers = {ledger.start: ledger for ledger in self._store.load_all()}
        warnings: list[str] = []
        try:
            files = self._source.files()
        except SourceUnavailableError as error:
            if not ledgers:
                raise
            warnings.append(f"{error.message} Usando só os dados já processados.")
            files = []

        parsed = [(f, self._cache.get(f.path, lambda path: READERS.read_if_known(path) or {})) for f in files]
        parsed = [(f, days) for f, days in parsed if days]
        parsed = self._standardize_names(parsed, ledgers, warnings)
        as_of = self._latest_punched_day(ledgers, [days for _, days in parsed])

        known_cycles = set(ledgers)  # ciclos que já existiam antes desta leitura
        dirty: set[date] = set()
        conflicts: list[DayChange] = []
        per_file: dict[str, dict[str, int]] = {}
        for file, days in parsed:  # do arquivo mais antigo para o mais novo
            counts = per_file.setdefault(file.name, {"read": len(days), "applied": 0, "ignored": 0})
            for day, record in sorted(days.items()):
                cycle = cycle_of(day, self._rules)
                start, end = cycle[0].start, cycle[-1].end
                ledger = ledgers.setdefault(start, CycleLedger(start, end))
                result = merge_day(
                    ledger.days.get(day),
                    StoredDay(record, file.name, file.modified),
                    frozen=end < as_of and start in known_cycles,
                )
                if result.kind in (MergeKind.ADDED, MergeKind.UPDATED):
                    ledger.days[day] = result.stored
                    counts["applied"] += 1
                    dirty.add(start)
                    if result.change:
                        ledger.changes.append(result.change)
                elif result.kind in (MergeKind.CONFLICT, MergeKind.OUTDATED) and result.change:
                    counts["ignored"] += 1
                    if result.kind is MergeKind.CONFLICT:
                        conflicts.append(result.change)

        for start in dirty:
            self._store.save(ledgers[start])
        report_files = [
            FileIngestion(
                name=f.name,
                modified=f.modified.isoformat(timespec="minutes"),
                days_read=per_file[f.name]["read"],
                applied=per_file[f.name]["applied"],
                in_use=sum(
                    1
                    for ledger in ledgers.values()
                    for s in ledger.days.values()
                    if s.source == f.name and s.modified == f.modified
                ),
                ignored=per_file[f.name]["ignored"],
            )
            for f, _ in parsed
        ]
        if conflicts:
            warnings.append(
                f"{len(conflicts)} dia(s) de ciclo já fechado vieram diferentes nos arquivos e foram ignorados "
                "(o ciclo fechado não muda). Veja a lista em Dados processados."
            )
        return sorted(ledgers.values(), key=lambda ledger: ledger.start), IngestionReport(
            report_files, conflicts, warnings
        )

    def _standardize_names(
        self,
        parsed: list[tuple[SourceFile, dict[date, DayRecord]]],
        ledgers: dict[date, CycleLedger],
        warnings: list[str],
    ) -> list[tuple[SourceFile, dict[date, DayRecord]]]:
        """Renomeia os espelhos soltos na pasta para o padrão, mantendo a data de modificação."""
        result, renames = [], {}
        for file, days in parsed:
            if is_standard(file.name):
                result.append((file, days))
                continue
            target = free_path(file.path.parent, standard_stem(days))
            try:
                os.rename(file.path, target)  # rename preserva o mtime, que decide qual versão vale
            except OSError:
                warnings.append(
                    f"Não consegui renomear {file.name} (aberto no Excel?). Os dados foram lidos; "
                    "o nome é padronizado na próxima leitura."
                )
                result.append((file, days))
                continue
            renames[file.name] = target.name
            result.append((SourceFile(target, file.modified, file.size), days))
        if renames:
            self._rename_sources(ledgers, renames)
        return result

    def _rename_sources(self, ledgers: dict[date, CycleLedger], renames: dict[str, str]) -> None:
        """Atualiza a origem gravada nos dias e no histórico para o nome novo do arquivo."""
        for ledger in ledgers.values():
            touched = False
            for day, stored in ledger.days.items():
                if stored.source in renames:
                    ledger.days[day] = replace(stored, source=renames[stored.source])
                    touched = True
            for index, change in enumerate(ledger.changes):
                if change.source in renames:
                    ledger.changes[index] = replace(change, source=renames[change.source])
                    touched = True
            if touched:
                self._store.save(ledger)

    @staticmethod
    def _latest_punched_day(ledgers: dict[date, CycleLedger], incoming: list[dict[date, DayRecord]]) -> date:
        days = [ledger.latest_punched_day() for ledger in ledgers.values()]
        days += [d for chunk in incoming for d, r in chunk.items() if r.has_punches]
        return max((d for d in days if d), default=date.min)
