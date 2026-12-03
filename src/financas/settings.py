"""Configuração da aplicação, lida de config/settings.json."""

from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "settings.json"


class SourcesSettings(BaseModel):
    timesheets: Path = Path("data/ponto")
    payslips: Path = Path("data/holerites")
    processed: Path = Path("data/processado")  # dados já consolidados (empilhados)
    mercado_livre: Path = Path("data/mercado-livre")  # planilha de vendas (vendas.xlsx)
    cartoes: Path = Path("data/cartoes")  # uma pasta por cartão com as faturas em PDF
    conta: Path = Path("data/conta")  # uma pasta por banco com os extratos da conta em PDF
    revenda: Path = Path("data/revenda")  # pedidos e vendas da revenda (revenda.json), registrados pela tela


class PayrollSettings(BaseModel):
    """Valores nulos significam "ler dos holerites"."""

    salary: Decimal | None = None
    hours_divisor: int = 200
    dsr_pct: Decimal | None = None
    ir_pct: Decimal | None = None
    december_payday: int = 30


class CalendarSettings(BaseModel):
    extra_holidays: list[date] = Field(default_factory=list)
    corpus_christi: bool = False


class BankHoursSettings(BaseModel):
    # False: valores só com as horas já batidas. True: projeta os dias futuros no ritmo recente.
    projection: bool = False


class Settings(BaseModel):
    # Começo dos dados: o que é de antes fica nas pastas, mas o sistema não lê nem usa.
    start: date | None = None
    host: str = "127.0.0.1"
    port: int = 8765
    open_browser: bool = True
    sources: SourcesSettings = Field(default_factory=SourcesSettings)
    payroll: PayrollSettings = Field(default_factory=PayrollSettings)
    calendar: CalendarSettings = Field(default_factory=CalendarSettings)
    banco_horas: BankHoursSettings = Field(default_factory=BankHoursSettings)

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        """Lê o JSON (ou usa os padrões) e resolve caminhos relativos a partir da raiz do projeto."""
        config_path = path or Path(os.environ.get("FINANCAS_CONFIG", DEFAULT_CONFIG_PATH))
        data = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        settings = cls.model_validate(data)
        settings.sources.timesheets = _resolve(settings.sources.timesheets)
        settings.sources.payslips = _resolve(settings.sources.payslips)
        settings.sources.processed = _resolve(settings.sources.processed)
        settings.sources.mercado_livre = _resolve(settings.sources.mercado_livre)
        settings.sources.cartoes = _resolve(settings.sources.cartoes)
        settings.sources.conta = _resolve(settings.sources.conta)
        settings.sources.revenda = _resolve(settings.sources.revenda)
        return settings


def _resolve(path: Path) -> Path:
    expanded = path.expanduser()
    return expanded if expanded.is_absolute() else (PROJECT_ROOT / expanded)
