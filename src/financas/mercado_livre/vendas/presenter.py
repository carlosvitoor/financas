from __future__ import annotations

from decimal import Decimal

from financas.core.money import to_float
from financas.core.months import START, span
from financas.mercado_livre.vendas import analysis as an
from financas.mercado_livre.vendas.domain import (
    Import,
    StockItem,
    Totals,
    by_month,
    by_product,
    cash_month,
    import_stats,
    imports,
    in_period,
    stock,
    totals,
)
from financas.mercado_livre.vendas.schemas import (
    AnalysisOut,
    CapitalOut,
    CashEventOut,
    CashMonthOut,
    EfficiencyOut,
    FileOut,
    ImportItemOut,
    ImportOut,
    ImportStatsOut,
    InsightOut,
    MonthOut,
    ProductOut,
    SaleOut,
    StockItemOut,
    StockLotOut,
    StockTotalsOut,
    SummaryOut,
    TotalsOut,
    TurnoverOut,
)
from financas.mercado_livre.vendas.service import State

FIRST_CASH_MONTH = START


def _pct(value: Decimal | None) -> float | None:
    return float(round(value * 100, 1)) if value is not None else None


def _totals(t: Totals) -> TotalsOut:
    return TotalsOut(
        sales=t.sales,
        units=t.units,
        cost=to_float(t.cost),
        received=to_float(t.received),
        profit=to_float(t.profit),
        margin_pct=_pct(t.margin),
        roi_pct=_pct(t.roi),
        avg_profit=to_float(t.profit / t.sales) if t.sales else None,
    )


def _month(m) -> MonthOut:
    return MonthOut(
        month=m.month,
        sales=m.totals.sales,
        cost=to_float(m.totals.cost),
        received=to_float(m.totals.received),
        profit=to_float(m.totals.profit),
    )


def _stock_item(i: StockItem) -> StockItemOut:
    return StockItemOut(
        name=i.name,
        bought=i.bought,
        sold=i.sold,
        available=i.available,
        lots=[
            StockLotOut(importacao=lot.order, quantity=lot.quantity, unit_cost=to_float(lot.unit_cost), old=lot.old)
            for lot in i.lots
        ],
        unit_expected=to_float(i.unit_expected),
        stock_value=to_float(i.stock_value),
        expected_profit=to_float(i.expected_profit),
        last_purchase=i.last_purchase,
        last_sale=i.last_sale,
        old_units=i.old_units,
        old_unit_paid=to_float(i.old_unit_paid),
    )


def _sale(s) -> SaleOut:
    return SaleOut(
        row=s.row,
        day=s.day,
        product=s.product,
        quantity=s.quantity,
        cost=to_float(s.cost),
        received=to_float(s.received),
        profit=to_float(s.profit),
        note=s.note,
        release=s.release,
        paid_on=s.paid_on,
    )


def _import(i: Import) -> ImportOut:
    return ImportOut(
        id=i.id,
        day=i.day,
        units=i.units,
        products=to_float(i.products),
        freight=to_float(i.freight),
        tax=to_float(i.tax),
        total=to_float(i.total),
        personal=to_float(i.personal),
        items=[
            ImportItemOut(
                product=p.product,
                quantity=p.quantity,
                cost=to_float(p.cost),
                freight=to_float(p.freight),
                tax=to_float(p.tax),
                full_cost=to_float(p.full_cost),
                unit_cost=to_float(p.full_cost / p.quantity),
                personal=p.personal,
            )
            for p in i.items
        ],
    )


def _stats(found: list[Import]) -> ImportStatsOut:
    st = import_stats(found)
    freight_unit, tax_unit = st.per_unit(st.freight), st.tax_per_unit
    return ImportStatsOut(
        count=st.count,
        units=st.units,
        products=to_float(st.products),
        freight=to_float(st.freight),
        tax=to_float(st.tax),
        total=to_float(st.total),
        taxed=st.taxed_count,
        tax_per_import=to_float(st.tax_per_import),
        tax_per_unit=to_float(tax_unit),
        freight_per_import=to_float(st.per_import(st.freight)),
        freight_per_unit=to_float(st.per_unit(st.freight)),
        extra_per_unit=to_float((freight_unit or 0) + (tax_unit or 0)) if freight_unit is not None else None,
        tax_rate_pct=_pct(st.tax_rate),
    )


def _cash(state: State, found: list[Import], today) -> list[CashMonthOut]:
    sales = state.history
    ends = [f"{today:%Y-%m}"] + [f"{s.paid_on:%Y-%m}" for s in sales] + [f"{i.day:%Y-%m}" for i in found if i.day]
    out = []
    for month in span(FIRST_CASH_MONTH, max(ends)):
        m = cash_month(month, found, sales)
        out.append(
            CashMonthOut(
                month=month,
                came_in=to_float(m.total("entrada")),
                went_out=to_float(m.total("saida")),
                balance=to_float(m.balance),
                sold=_totals(m.sales_totals),
                pending=to_float(sum((s.received for s in m.pending()), Decimal(0))),
                events=[
                    CashEventOut(
                        day=e.day,
                        direction=e.direction,
                        kind=e.kind,
                        label=e.label,
                        detail=e.detail,
                        amount=to_float(e.amount),
                    )
                    for e in m.events
                ],
                sales=[_sale(s) for s in m.sales],
            )
        )
    return out


def _analysis(state: State, found: list[Import], items: list[StockItem], today) -> AnalysisOut:
    cap = an.capital(state.purchases, state.history, items, today)
    eff = an.efficiency(found)
    turns = an.turnover(state.purchases, items, today)
    return AnalysisOut(
        capital=CapitalOut(
            invested=to_float(cap.invested),
            recovered=to_float(cap.recovered),
            to_receive=to_float(cap.to_receive),
            stock_value=to_float(cap.stock_value),
            profit=to_float(cap.profit),
            missing=to_float(cap.missing),
            progress_pct=_pct(cap.progress),
        ),
        efficiency=[
            EfficiencyOut(
                id=e.imp.id,
                day=e.imp.day,
                units=e.imp.units,
                products=to_float(e.imp.products),
                freight=to_float(e.imp.freight),
                tax=to_float(e.imp.tax),
                freight_pct=_pct(e.freight_rate),
                tax_pct=_pct(e.tax_rate),
                extra_per_unit=to_float(e.extra_per_unit),
                heavy=e.heavy,
            )
            for e in eff
        ],
        turnover=[
            TurnoverOut(
                name=t.item.name,
                available=t.item.available,
                next_cost=to_float(t.item.next_cost),
                unit_expected=to_float(t.item.unit_expected),
                stock_value=to_float(t.item.stock_value),
                first_in=t.first_in,
                days=t.days,
                share_pct=_pct(t.item.stock_value / cap.stock_value) if cap.stock_value else None,
            )
            for t in turns
            if t.item.available > 0
        ],
        days_to_sell=to_float(an.days_to_sell(state.purchases, state.history)),
        insights=[InsightOut(tone=i.tone, title=i.title, detail=i.detail) for i in an.insights(cap, eff, turns)],
    )


def present_summary(state: State, year: int | None, today) -> SummaryOut:
    all_sales = state.sales
    sales = in_period(all_sales, year)
    months = by_month(sales, year)
    with_sales = [m for m in months if m.totals.sales]
    best = max(with_sales, key=lambda m: m.totals.profit, default=None)
    items = stock(state.purchases, state.history) if state.purchases else []
    profits = [i.expected_profit for i in items if i.expected_profit is not None and i.available > 0]
    found = imports(state.purchases)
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
                cost=to_float(p.totals.cost),
                received=to_float(p.totals.received),
                profit=to_float(p.totals.profit),
                margin_pct=_pct(p.totals.margin),
                last_sale=p.last_sale,
            )
            for p in by_product(sales)
        ],
        recent=[_sale(s) for s in sorted(sales, key=lambda s: (s.day, s.row), reverse=True)[:20]],
        losses=sum(1 for s in sales if s.profit < 0),
        best_month=_month(best) if best else None,
        stock=[_stock_item(i) for i in items],
        stock_totals=StockTotalsOut(
            products=sum(1 for i in items if i.available > 0),
            units=sum(max(i.available, 0) for i in items),
            value=to_float(sum((i.stock_value for i in items), Decimal(0))),
            expected_profit=to_float(sum(profits, Decimal(0))) if profits else None,
            out_of_stock=sum(1 for i in items if i.bought > 0 and i.available == 0),
            oversold=sum(1 for i in items if i.available < 0),
        ),
        imports=[_import(i) for i in found],
        import_stats=_stats(found),
        cash=_cash(state, found, today),
        to_receive=to_float(sum((s.received for s in state.history if s.paid_on > today), Decimal(0))),
        analysis=_analysis(state, found, items, today),
    )
