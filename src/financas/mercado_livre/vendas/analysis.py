"""Análise do Mercado Livre: retorno do investimento, eficiência das importações, giro do estoque e insights.

Tudo sai do que foi cadastrado (importações e vendas). Itens pessoais ficam de fora.
A margem-alvo é da tela (cada um ajusta a sua): aqui só o que não depende dela.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financas.core.money import brl
from financas.mercado_livre.vendas.domain import Import, StockItem, product_key
from financas.mercado_livre.vendas.sheet import Purchase, Sale

D = Decimal
HEAVY_FREIGHT = D("0.5")  # frete acima de 50% do valor dos produtos: caixa ineficiente
STALE_DAYS = 60  # parado há mais de 60 dias
CONCENTRATED = D("0.2")  # um produto com mais de 20% do capital parado


@dataclass(frozen=True)
class Capital:
    invested: Decimal  # tudo que foi gasto nas importações (só o que é para venda)
    recovered: Decimal  # dinheiro de vendas que já liberou
    to_receive: Decimal  # vendido, liberando depois de hoje
    stock_value: Decimal  # parado no estoque (custo médio)
    profit: Decimal  # lucro das vendas feitas

    @property
    def back(self) -> Decimal:
        """O que já voltou ou vai voltar das vendas feitas."""
        return self.recovered + self.to_receive

    @property
    def missing(self) -> Decimal:
        """Quanto falta voltar para pagar o investido."""
        return max(self.invested - self.back, D(0))

    @property
    def progress(self) -> Decimal | None:
        return min(self.back / self.invested, D(1)) if self.invested else None


def capital(purchases: Sequence[Purchase], sales: Sequence[Sale], items: Sequence[StockItem], today: date) -> Capital:
    return Capital(
        invested=sum((p.full_cost for p in purchases if not p.personal), D(0)),
        recovered=sum((s.received for s in sales if s.paid_on <= today), D(0)),
        to_receive=sum((s.received for s in sales if s.paid_on > today), D(0)),
        stock_value=sum((i.stock_value for i in items), D(0)),
        profit=sum((s.profit for s in sales), D(0)),
    )


@dataclass(frozen=True)
class Efficiency:
    imp: Import
    freight_rate: Decimal | None  # frete / valor dos produtos
    tax_rate: Decimal | None  # imposto / valor dos produtos (None sem imposto lançado ou produto de R$ 0)
    extra_per_unit: Decimal  # frete + imposto por unidade

    @property
    def heavy(self) -> bool:
        return self.freight_rate is not None and self.freight_rate > HEAVY_FREIGHT


def efficiency(found: Sequence[Import]) -> list[Efficiency]:
    out = []
    for i in found:
        rate = lambda v, i=i: v / i.products if i.products else None  # noqa: E731
        extra = (i.freight + i.tax) / i.units if i.units else D(0)
        out.append(Efficiency(i, rate(i.freight), rate(i.tax) if i.tax else None, extra.quantize(D("0.01"))))
    return out


@dataclass(frozen=True)
class Turnover:
    item: StockItem
    first_in: date | None  # entrada mais antiga do produto
    days: int | None  # dias desde a entrada mais antiga (só se ainda tem unidade)


def turnover(purchases: Sequence[Purchase], items: Sequence[StockItem], today: date) -> list[Turnover]:
    first: dict[str, date] = {}
    for p in purchases:
        if p.day and not p.personal:
            k = product_key(p.product)
            first[k] = min(first.get(k, p.day), p.day)
    out = []
    for i in items:
        start = first.get(i.key)
        days = (today - start).days if start and i.available > 0 else None
        out.append(Turnover(i, start, days))
    return sorted(out, key=lambda t: -(t.days or -1))


def days_to_sell(purchases: Sequence[Purchase], sales: Sequence[Sale]) -> Decimal | None:
    """Média de dias entre a primeira entrada do produto e cada venda dele."""
    first: dict[str, date] = {}
    for p in purchases:
        if p.day and not p.personal:
            k = product_key(p.product)
            first[k] = min(first.get(k, p.day), p.day)
    waits = [(s.day - first[product_key(s.product)]).days for s in sales if product_key(s.product) in first]
    return (D(sum(waits)) / len(waits)).quantize(D("0.1")) if waits else None


@dataclass(frozen=True)
class Insight:
    tone: str  # ok | warn | info
    title: str
    detail: str


def _pct(value: Decimal) -> str:
    return f"{value * 100:.0f}%"


def insights(cap: Capital, eff: Sequence[Efficiency], turns: Sequence[Turnover]) -> list[Insight]:
    out = []
    if cap.invested:
        if cap.missing:
            detail = f"investido {brl(cap.invested)}; já voltou {brl(cap.recovered)}"
            if cap.to_receive:
                detail += f" e {brl(cap.to_receive)} estão a receber"
            detail += f" ({_pct(cap.progress or D(0))}). No estoque há {brl(cap.stock_value)} parados."
            out.append(Insight("warn", f"Faltam {brl(cap.missing)} para recuperar o investido", detail))
        else:
            out.append(Insight("ok", "O investido já voltou", f"lucro das vendas: {brl(cap.profit)}"))

    paid = [e for e in eff if e.imp.products and e.imp.units]
    units = sum(e.imp.units for e in paid)
    if units:
        per_unit = sum((e.imp.freight for e in paid), D(0)) / units
        low = min(e.imp.freight / e.imp.units for e in paid)
        high = max(e.imp.freight / e.imp.units for e in paid)
        floor = per_unit / HEAVY_FREIGHT  # produto abaixo disso paga mais de 50% de frete
        out.append(
            Insight(
                "info",
                f"O frete sai por volta de {brl(per_unit.quantize(D('0.01')))} por unidade",
                f"de {brl(low.quantize(D('0.01')))} a {brl(high.quantize(D('0.01')))} por unidade, em qualquer "
                f"tamanho de caixa. Produto abaixo de {brl(floor.quantize(D('1')))} paga mais de "
                f"{_pct(HEAVY_FREIGHT)} do valor só em frete: compensa importar itens mais caros.",
            )
        )
    heavy = [e for e in eff if e.heavy]
    if heavy:
        worst = max(heavy, key=lambda e: e.freight_rate or D(0))
        out.append(
            Insight(
                "warn",
                f"{len(heavy)} importação(ões) com frete acima de {_pct(HEAVY_FREIGHT)} do produto",
                f"a pior é a #{worst.imp.id}: frete de {brl(worst.imp.freight)} para {brl(worst.imp.products)} "
                f"em produtos ({_pct(worst.freight_rate or D(0))}).",
            )
        )

    stock = [t.item for t in turns if t.item.available > 0]
    if cap.stock_value and stock:
        top = max(stock, key=lambda i: i.stock_value)
        share = top.stock_value / cap.stock_value
        if share > CONCENTRATED:
            out.append(
                Insight(
                    "info",
                    f"{_pct(share)} do capital parado está em um produto",
                    f"{top.name}: {brl(top.stock_value)} de {brl(cap.stock_value)}. Vender ele primeiro libera mais caixa.",
                )
            )

    untaxed = [e.imp for e in eff if not e.imp.tax]
    if untaxed:
        ids = ", ".join(f"#{i.id}" for i in untaxed)
        out.append(
            Insight(
                "warn",
                f"{len(untaxed)} importação(ões) ainda sem imposto",
                f"{ids}: o custo médio desses produtos vai subir quando o imposto for lançado. "
                "Cuidado ao vender abaixo do preço mínimo.",
            )
        )

    stale = [t for t in turns if t.days is not None and t.days > STALE_DAYS]
    if stale:
        value = sum((t.item.stock_value for t in stale), D(0))
        out.append(
            Insight(
                "warn",
                f"{len(stale)} produto(s) parado(s) há mais de {STALE_DAYS} dias",
                f"{brl(value)} presos. O mais antigo: {stale[0].item.name} ({stale[0].days} dias).",
            )
        )
    return out
