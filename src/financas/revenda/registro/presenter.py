"""Relatório da revenda -> formato da API."""

from __future__ import annotations

from datetime import date

from financas.revenda.registro.domain import PRODUCT, SELF, ZERO, ResaleReport, Supplier, name_key
from financas.revenda.registro.schemas import (
    ResaleCustomerOut,
    ResaleMonthOut,
    ResaleOrderItemOut,
    ResaleOrderOut,
    ResaleProductOut,
    ResaleSaleOut,
    ResaleSummaryOut,
    ResaleSupplierOut,
    ResaleSupplierProfileOut,
    ResaleTotalsOut,
)
from financas.revenda.registro.service import DEFAULT_SALE_FREIGHT


def _registry(report: ResaleReport, suppliers: list[Supplier]) -> list[ResaleSupplierProfileOut]:
    """Cadastro + números dos pedidos; quem só aparece em pedidos entra com id 0 (para cadastrar)."""
    stats = {name_key(s.name): s for s in report.suppliers}
    out = []
    for s in suppliers:
        line = stats.pop(name_key(s.name), None)
        out.append(
            ResaleSupplierProfileOut(
                id=s.id,
                name=s.name,
                unit_costs=[float(c) for c in s.unit_costs],
                freight_min=float(s.freight_min),
                freight_max=float(s.freight_max),
                min_units=s.min_units,
                pix_names=list(s.pix_names),
                note=s.note,
                orders=line.orders if line else 0,
                units=line.units if line else 0,
                spent=float(line.spent) if line else 0.0,
                last_order=line.last_order if line else None,
            )
        )
    out.extend(
        ResaleSupplierProfileOut(
            id=0,
            name=line.name,
            unit_costs=[],
            freight_min=0,
            freight_max=0,
            min_units=0,
            pix_names=[],
            note="",
            orders=line.orders,
            units=line.units,
            spent=float(line.spent),
            last_order=line.last_order,
        )
        for line in stats.values()
    )
    return out


def present(report: ResaleReport, today: date, suppliers: list[Supplier] | None = None) -> ResaleSummaryOut:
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
        product=PRODUCT,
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
        registry=_registry(report, suppliers or []),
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
