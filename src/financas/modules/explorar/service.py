"""Caso de uso de "Monte sua visão": acha a fonte pedida (em qualquer módulo) e responde a pergunta."""

from __future__ import annotations

from datetime import date

from financas.core.datasets import Dataset, DatasetSpec
from financas.core.errors import AppError
from financas.core.snapshot import VersionedCache, data_version, watched_paths
from financas.modules.explorar.domain import FieldInfo, Filter, Query, Result, describe_fields, detail_rows, run


class UnknownDatasetError(AppError):
    code = "unknown_dataset"
    http_status = 404


class ExplorarService:
    def __init__(self, ctx, today: date) -> None:
        self._ctx = ctx
        self._today = today
        # a tela pergunta a cada mudança de controle: a fonte só é remontada quando um arquivo de dados muda
        self._cache: VersionedCache = ctx.singleton("explorar.cache", VersionedCache)

    def specs(self) -> list[tuple[DatasetSpec, str]]:
        """(fonte, título do módulo) de todos os módulos que declaram `datasets`."""
        from financas.modules import MODULES  # importado aqui: este módulo também faz parte de MODULES

        return [(spec, m.title) for m in MODULES for spec in m.datasets]

    def dataset(self, dataset_id: str) -> Dataset:
        spec = next((s for s, _ in self.specs() if s.id == dataset_id), None)
        if spec is None:
            raise UnknownDatasetError(f"Fonte de dados desconhecida: {dataset_id}.")
        version = data_version(watched_paths(self._ctx.settings), self._today)
        return self._cache.compute(version, dataset_id, lambda: spec.load(self._ctx, self._today))

    def fields(self, dataset_id: str) -> tuple[Dataset, list[FieldInfo]]:
        data = self.dataset(dataset_id)
        return data, describe_fields(data)

    def query(self, dataset_id: str, query: Query) -> Result:
        return run(self.dataset(dataset_id), query, self._today)

    def rows(self, dataset_id: str, filters: list[Filter], limit: int) -> tuple[Dataset, list[dict], int]:
        data = self.dataset(dataset_id)
        rows, total = detail_rows(data, filters, self._today, limit)
        return data, rows, total
