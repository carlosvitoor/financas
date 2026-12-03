"""Relatório da revenda -> formato da API."""

from __future__ import annotations

from datetime import date

from financas.revenda.registro.domain import SELF, ZERO, ResaleReport
from financas.revenda.registro.schemas import (
    ResaleCustomerOut,
    ResaleMonthOut,
    ResaleOrderItemOut,
    ResaleOrderOut,
    ResaleProductOut,
    ResaleSaleOut,
    ResaleSummaryOut,
    ResaleSupplierOut,
    ResaleTotalsOut,
)
from financas.revenda.registro.service import DEFAULT_SALE_FREIGHT


def present(report: ResaleReport, today: date) -> ResaleSummaryOut:
    received = report.received
    profit = report.profit
    to_customers = [r for r in report.sales if not r.sale.for_me]
    totals = ResaleTotalsOut(
        profit=float(profit),
        for_me_units=sum(r.sale.quantity for r in report.for_me),
        for_me_cost=float(report.for_me_cost),
        received=float(received),
        freight_charged=float(sum((r.sale.freight for r in to_customers), ZERO)),
        sold_cost=float(sum((r.cost for r in to_customers), ZERO)),
        sales=len(to_customers),
        units_sold=sum(r.sale.quantity for r in to_customers),
        orders=len(report.orders),
        units_ordered=sum(o.units for o in report.orders),
        spent=float(report.spent),
        freight_paid=float(sum((o.freight for o in report.orders), ZERO)),
        on_hand=sum(max(p.on_hand, 0) for p in report.products),
        stock_value=float(sum((p.stock_value for p in report.products), ZERO)),
        cash=float(received - report.spent),
        margin_pct=float(profit / received * 100) if received else None,
    )
    return ResaleSummaryOut(
        today=today,
        default_freight=float(DEFAULT_SALE_FREIGHT),
        self_name=SELF,
        problems=report.problems,
        totals=totals,
        months=[
            ResaleMonthOut(
                month=m.month,
                spent=float(m.spent),
                received=float(m.received),
                profit=float(m.profit),
                for_me_cost=float(m.for_me_cost),
                sales=m.sales,
                units=m.units,
            )
            for m in report.months
        ],
        products=[
            ResaleProductOut(
                name=p.name,
                ordered=p.ordered,
                sold=p.sold,
                on_hand=p.on_hand,
                unit_cost=float(p.unit_cost) if p.unit_cost is not None else None,
                avg_price=float(p.avg_price) if p.avg_price is not None else None,
                stock_value=float(p.stock_value),
            )
            for p in report.products
        ],
        suppliers=[
            ResaleSupplierOut(
                name=s.name,
                orders=s.orders,
                units=s.units,
                spent=float(s.spent),
                freight=float(s.freight),
                last_order=s.last_order,
            )
            for s in report.suppliers
        ],
        customers=[
            ResaleCustomerOut(
                name=c.name,
                sales=c.sales,
                units=c.units,
                received=float(c.received),
                profit=float(c.profit),
                last_sale=c.last_sale,
            )
            for c in report.customers
        ],
        orders=[
            ResaleOrderOut(
                id=o.id,
                day=o.day,
                supplier=o.supplier,
                items=[
                    ResaleOrderItemOut(
                        product=i.product,
                        quantity=i.quantity,
                        unit_cost=float(i.unit_cost),
                    )
                    for i in o.items
                ],
                units=o.units,
                freight=float(o.freight),
                total=float(o.total),
                note=o.note,
            )
            for o in report.orders
        ],
        sales=[
            ResaleSaleOut(
                id=r.sale.id,
                day=r.sale.day,
                customer=r.sale.customer,
                product=r.sale.product,
                quantity=r.sale.quantity,
                unit_price=float(r.sale.unit_price),
                freight=float(r.sale.freight),
                received=float(r.sale.received),
                cost=float(r.cost),
                profit=float(r.profit),
                unknown_cost=r.unknown_cost,
                for_me=r.sale.for_me,
                note=r.sale.note,
            )
            for r in report.sales
        ],
    )
