from __future__ import annotations

from decimal import Decimal

from financas.mercado_livre.vendas.domain import StockItem, Totals, by_month, by_product, in_period, stock, totals
from financas.mercado_livre.vendas.schemas import (
    FileOut,
    MonthOut,
    ProductOut,
    SaleOut,
    StockItemOut,
    StockTotalsOut,
    SummaryOut,
    TotalsOut,
)
from financas.mercado_livre.vendas.service import State


def _f(value: Decimal | None) -> float | None:
    return float(round(value, 2)) if value is not None else None


def _pct(value: Decimal | None) -> float | None:
    return float(round(value * 100, 1)) if value is not None else None


def _totals(t: Totals) -> TotalsOut:
    return TotalsOut(
        sales=t.sales,
        units=t.units,
        cost=_f(t.cost),
        received=_f(t.received),
        profit=_f(t.profit),
        margin_pct=_pct(t.margin),
        roi_pct=_pct(t.roi),
        avg_profit=_f(t.profit / t.sales) if t.sales else None,
    )


def _month(m) -> MonthOut:
    return MonthOut(
        month=m.month,
        sales=m.totals.sales,
        cost=_f(m.totals.cost),
        received=_f(m.totals.received),
        profit=_f(m.totals.profit),
    )


def _stock_item(i: StockItem) -> StockItemOut:
    return StockItemOut(
        name=i.name,
        bought=i.bought,
        sold=i.sold,
        available=i.available,
        unit_cost=_f(i.unit_cost),
        unit_expected=_f(i.unit_expected),
        stock_value=_f(i.stock_value),
        expected_profit=_f(i.expected_profit),
        last_purchase=i.last_purchase,
        last_sale=i.last_sale,
    )


def present_summary(state: State, year: int | None, today) -> SummaryOut:
    all_sales = state.sales
    sales = in_period(all_sales, year)
    months = by_month(sales, year)
    with_sales = [m for m in months if m.totals.sales]
    best = max(with_sales, key=lambda m: m.totals.profit, default=None)
    items = stock(state.purchases, state.history) if state.purchases else []
    profits = [i.expected_profit for i in items if i.expected_profit is not None and i.available > 0]
    return SummaryOut(
        today=today,
        year=year,
        years=sorted({s.day.year for s in all_sales} | {today.year}),
        files=[
            FileOut(kind=f.spec.kind, name=f.spec.file_name, exists=f.exists, modified=f.modified) for f in state.files
        ],
        problems=state.problems,
        totals=_totals(totals(sales)),
        months=[_month(m) for m in months],
        products=[
            ProductOut(
                name=p.name,
                sales=p.totals.sales,
                units=p.totals.units,
                cost=_f(p.totals.cost),
                received=_f(p.totals.received),
                profit=_f(p.totals.profit),
                margin_pct=_pct(p.totals.margin),
                last_sale=p.last_sale,
            )
            for p in by_product(sales)
        ],
        recent=[
            SaleOut(
                row=s.row,
                day=s.day,
                product=s.product,
                quantity=s.quantity,
                cost=_f(s.cost),
                received=_f(s.received),
                profit=_f(s.profit),
                note=s.note,
            )
            for s in sorted(sales, key=lambda s: (s.day, s.row), reverse=True)[:20]
        ],
        losses=sum(1 for s in sales if s.profit < 0),
        best_month=_month(best) if best else None,
        stock=[_stock_item(i) for i in items],
        stock_totals=StockTotalsOut(
            products=sum(1 for i in items if i.available > 0),
            units=sum(max(i.available, 0) for i in items),
            value=_f(sum((i.stock_value for i in items), Decimal(0))),
            expected_profit=_f(sum(profits, Decimal(0))) if profits else None,
            out_of_stock=sum(1 for i in items if i.bought > 0 and i.available == 0),
            oversold=sum(1 for i in items if i.available < 0),
        ),
    )
