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


class BenefitFixedSettings(BaseModel):
    """Despesa fixa paga com o cartão de benefícios."""

    name: str
    category: str  # categoria do cartão que paga (ids em gastos/beneficios/domain.py)
    amount: Decimal  # valor de cada pagamento
    every: int = 1  # a cada quantos meses
    day: int | None = None  # dia do mês (ou o próximo dia útil); vazio = sem dia certo
    first: str | None = None  # "AAAA-MM" de um mês com pagamento (para quem é a cada 2 meses ou mais)


class BenefitSettings(BaseModel):
    """Cartão de benefícios: crédito por mês em cada categoria (ids em gastos/beneficios/domain.py)."""

    name: str = "Cartão de benefícios"
    monthly: dict[str, Decimal] = Field(default_factory=dict)
    fixed: list[BenefitFixedSettings] = Field(default_factory=list)


class WatchSettings(BaseModel):
    """Lugar acompanhado em Onde economizar: casa pelo nome do lançamento ou pela categoria."""

    name: str
    words: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)


class EstimateSettings(BaseModel):
    """Entrada que ainda não é certa, para o plano de economia (ex.: hora extra que ainda não foi feita)."""

    month: str  # "AAAA-MM"
    label: str
    amount: Decimal
    day: int | None = None  # None: no dia da folha daquele mês


class ApartmentSettings(BaseModel):
    """Meta do apartamento: o imóvel que se quer e as regras do financiamento (confira numa simulação no banco)."""

    price: Decimal = Decimal(0)  # 0: sem meta
    down_min: Decimal = Decimal("0.20")  # entrada mínima exigida
    costs: Decimal = Decimal("0.05")  # ITBI, cartório, registro e avaliação, sobre o preço (só em dinheiro)
    rate_year: Decimal = Decimal("0.105")  # juros ao ano
    months: int = 420
    income_share: Decimal = Decimal("0.30")  # parte da renda bruta que a parcela pode usar
    insurance: Decimal = Decimal(150)  # seguros obrigatórios por mês
    condo: Decimal = Decimal(0)  # condomínio esperado no apartamento novo
    yearly_extra: Decimal = Decimal(0)  # quanto amortizar por ano depois de comprar (13º, banco de horas)
    fgts_every: int = 24  # meses entre usos do FGTS para amortizar (a lei pede no mínimo 2 anos)
    housing: list[str] = Field(default_factory=lambda: ["Aluguel", "Condomínio"])  # moradia de hoje, nas fixas


class PlanSettings(BaseModel):
    """Plano de economia: quanto fica para o dia a dia por mês, até quando, e entradas estimadas."""

    daily: Decimal = Decimal(0)
    card: str | None = None  # pasta do cartão do dia a dia (ex.: "nubank"); None: cartões e conta juntos
    start: date | None = None  # dia em que o plano começou; None: hoje
    until: str | None = None  # "AAAA-MM"; None: 12 meses a partir do atual
    estimates: list[EstimateSettings] = Field(default_factory=list)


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
    beneficio: BenefitSettings = Field(default_factory=BenefitSettings)
    economizar: list[WatchSettings] = Field(default_factory=list)
    plano: PlanSettings = Field(default_factory=PlanSettings)
    apartamento: ApartmentSettings = Field(default_factory=ApartmentSettings)
    config_path: Path | None = Field(default=None, exclude=True)  # de onde foi lido (para reler quando mudar)

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        """Lê o JSON (ou usa os padrões) e resolve caminhos relativos a partir da raiz do projeto."""
        config_path = (path or Path(os.environ.get("FINANCAS_CONFIG", DEFAULT_CONFIG_PATH))).resolve()
        if config_path.suffix != ".json":
            raise ValueError(f"A configuração precisa ser um arquivo .json: {config_path.name}")
        data = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        settings = cls.model_validate(data)
        settings.sources.timesheets = _resolve(settings.sources.timesheets)
        settings.sources.payslips = _resolve(settings.sources.payslips)
        settings.sources.processed = _resolve(settings.sources.processed)
        settings.sources.mercado_livre = _resolve(settings.sources.mercado_livre)
        settings.sources.cartoes = _resolve(settings.sources.cartoes)
        settings.sources.conta = _resolve(settings.sources.conta)
        settings.sources.revenda = _resolve(settings.sources.revenda)
        settings.config_path = config_path
        return settings


def _resolve(path: Path) -> Path:
    expanded = path.expanduser()
    return expanded if expanded.is_absolute() else (PROJECT_ROOT / expanded)
