"""Contexto da aplicação: objetos compartilhados, criados uma vez (composition root)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from financas.core.calendar import BrazilCalendar
from financas.core.categorias import Taxonomy
from financas.core.filecache import FileCache
from financas.core.preferences import Preferences
from financas.core.snapshot import VersionedCache, current_version
from financas.core.sources import FolderSource
from financas.settings import Settings

T = TypeVar("T")


@dataclass
class AppContext:
    settings: Settings
    calendar: BrazilCalendar
    sources: dict[str, FolderSource]
    _singletons: dict[str, Any] = field(default_factory=dict)
    _stamp: tuple[int, int] | None = None  # (modificação, tamanho) do settings.json lido
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @classmethod
    def build(cls, settings: Settings) -> AppContext:
        calendar = BrazilCalendar(settings.calendar.extra_holidays, settings.calendar.corpus_christi)
        sources = {
            "timesheets": FolderSource(settings.sources.timesheets, [".xlsx"]),
            "payslips": FolderSource(settings.sources.payslips, [".pdf"]),
        }
        ctx = cls(settings, calendar, sources)
        ctx._stamp = _stamp(settings)
        return ctx

    def fresh(self) -> AppContext:
        """Relê o settings.json se ele mudou (dia a dia, cartão, apartamento...): o sistema segue a fonte sem
        reiniciar. Caches de arquivo continuam (dependem só dos arquivos)."""
        stamp = _stamp(self.settings)
        if stamp is None or stamp == self._stamp:
            return self
        with self._lock:
            if _stamp(self.settings) != self._stamp:
                new = Settings.load(self.settings.config_path)
                built = AppContext.build(new)
                self.settings, self.calendar, self.sources = new, built.calendar, built.sources
                # serviços montados com a configuração velha (perfil de folha, ponto) são refeitos no próximo uso
                self._singletons = {k: v for k, v in self._singletons.items() if k.endswith(".cache")}
                self._stamp = built._stamp
        return self

    # -- onde ficam os dados: só o contexto sabe (trocar a organização = mudar aqui) ----------------------

    def folder(self, name: str) -> Path:
        """Pasta de uma fonte de documentos: "cartoes", "conta", "payslips", "timesheets", "mercado_livre",
        "revenda". Só os conectores (o `api.py` de cada área) pedem pastas."""
        return getattr(self.settings.sources, name)

    def data_file(self, name: str) -> Path:
        """O que você informa ou decide: data/processado/<nome>.json (lido e gravado por `core.jsonfile`)."""
        return self.settings.sources.processed / f"{name}.json"

    def data_dir(self, name: str) -> Path:
        """Subpasta de data/processado (ponto consolidado, caches)."""
        return self.settings.sources.processed / name

    def memo(self, key: str, factory: Callable[[], T]) -> T:
        """O mesmo dado calculado uma vez enquanto os arquivos não mudam (faturas, extrato, contas fixas...):
        todas as telas recebem o mesmo objeto. Fora de uma requisição (testes, scripts), calcula sempre."""
        version = current_version()
        if version is None:
            return factory()
        cache: VersionedCache = self.singleton("memo", VersionedCache)
        hit = cache.get(version, key)
        if hit is None:
            hit = factory()
            cache.put(version, key, hit)
        return hit

    def taxonomy(self) -> Taxonomy:
        """Categorias (grupo -> categoria) padrão + as suas, de data/categorias.json. Lido a cada uso: muda pela tela."""
        return self.memo("taxonomia", lambda: Taxonomy.load(self.settings.sources.processed.parent / "categorias.json"))

    def preferences(self) -> Preferences:
        """Suas decisões (necessidades, sessões semanais...), de data/processado/preferencias.json."""
        return self.memo(
            "preferencias", lambda: Preferences.load(self.settings.sources.processed / "preferencias.json")
        )

    def file_cache(self, name: str) -> FileCache:
        """Cache de PDFs já lidos, em memória e em data/processado/cache/<nome> (sobrevive a reiniciar)."""
        return self.singleton(f"{name}.cache", lambda: FileCache(self.data_dir("cache") / name))

    def singleton(self, key: str, factory: Callable[[], T]) -> T:
        """Cria na primeira chamada e reutiliza depois (caches de arquivo, serviços)."""
        if key not in self._singletons:
            self._singletons[key] = factory()
        return self._singletons[key]


def _stamp(settings: Settings) -> tuple[int, int] | None:
    path = settings.config_path
    if path is None or not path.exists():
        return None
    st = path.stat()
    return st.st_mtime_ns, st.st_size
