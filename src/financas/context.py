"""Contexto da aplicação: objetos compartilhados, criados uma vez (composition root)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from financas.core.calendar import BrazilCalendar
from financas.core.categorias import Taxonomy
from financas.core.filecache import FileCache
from financas.core.preferences import Preferences
from financas.core.sources import FolderSource
from financas.payslips import PayrollProfileProvider, PayslipRepository
from financas.settings import Settings

T = TypeVar("T")


@dataclass
class AppContext:
    settings: Settings
    calendar: BrazilCalendar
    sources: dict[str, FolderSource]
    payslips: PayslipRepository
    profiles: PayrollProfileProvider
    _singletons: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def build(cls, settings: Settings) -> AppContext:
        calendar = BrazilCalendar(settings.calendar.extra_holidays, settings.calendar.corpus_christi)
        sources = {
            "timesheets": FolderSource(settings.sources.timesheets, [".xlsx"]),
            "payslips": FolderSource(settings.sources.payslips, [".pdf"]),
        }
        payslips = PayslipRepository(sources["payslips"], FileCache(settings.sources.processed / "cache" / "holerites"))
        profiles = PayrollProfileProvider(settings.payroll, payslips)
        return cls(settings, calendar, sources, payslips, profiles)

    def taxonomy(self) -> Taxonomy:
        """Categorias (grupo -> categoria) padrão + as suas, de data/categorias.json. Lido a cada uso: muda pela tela."""
        return Taxonomy.load(self.settings.sources.processed.parent / "categorias.json")

    def preferences(self) -> Preferences:
        """Suas decisões (necessidades, sessões semanais...), de data/processado/preferencias.json."""
        return Preferences.load(self.settings.sources.processed / "preferencias.json")

    def file_cache(self, name: str) -> FileCache:
        """Cache de PDFs já lidos, em memória e em data/processado/cache/<nome> (sobrevive a reiniciar)."""
        return self.singleton(f"{name}.cache", lambda: FileCache(self.settings.sources.processed / "cache" / name))

    def singleton(self, key: str, factory: Callable[[], T]) -> T:
        """Cria na primeira chamada e reutiliza depois (caches de arquivo, serviços)."""
        if key not in self._singletons:
            self._singletons[key] = factory()
        return self._singletons[key]
