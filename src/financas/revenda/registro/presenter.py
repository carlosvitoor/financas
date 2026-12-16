"""Relatório da revenda -> formato da API."""

from __future__ import annotations

from datetime import date

from financas.revenda.registro.domain import PRODUCT, SELF, ZERO, OrderResult, ResaleReport, Supplier, name_key
from financas.revenda.registro.schemas import (
    ResaleCustomerOut,
    ResaleMonthOut,
    ResaleOrderItemOut,
    ResaleOrderOut,
    ResaleOrderSaleOut,
    ResaleProductOut,
    ResaleSaleOrderOut,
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


def _result(r: OrderResult) -> dict:
    """Quanto o pedido vendeu, sobrou, recebeu e lucrou, com as vendas dele."""
    return {
        "sold": r.sold,
        "for_me": r.for_me,
        "left": r.left,
        "received": float(r.received),
        "to_receive": float(r.to_receive),
        "profit": float(r.profit),
        "sales": [
            ResaleOrderSaleOut(
                sale_id=p.sale.id,
                day=p.sale.day,
                customer=p.sale.customer,
                units=p.units,
                received=float(p.received),
                for_me=p.sale.for_me,
                chosen=p.chosen,
            )
            for p in sorted(r.parts, key=lambda p: (p.sale.day, p.sale.id))
        ],
    }


def present(report: ResaleReport, today: date, suppliers: list[Supplier] | None = None) -> ResaleSummaryOut:
    to_customers = [s for s in report.sales if not s.for_me]
    totals = ResaleTotalsOut(
        profit=float(report.profit),
        for_me_units=sum(s.quantity for s in report.for_me),
        received=float(report.received),
        freight_charged=float(sum((s.freight for s in to_customers), ZERO)),
        sales=len(to_customers),
        units_sold=sum(s.quantity for s in to_customers),
        orders=len(report.orders),
        units_ordered=sum(o.units for o in report.orders),
        spent=float(report.spent),
        freight_paid=float(sum((o.freight for o in report.orders), ZERO)),
        on_hand=sum(max(p.on_hand, 0) for p in report.products),
        to_receive=float(sum((s.received for s in report.next_sales), ZERO)),
        to_pay=float(sum((o.total for o in report.next_orders), ZERO)),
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
                **_result(report.by_order[o.id]),
            )
            for o in [*reversed(report.next_orders), *report.orders]
        ],
        sales=[
            ResaleSaleOut(
                id=s.id,
                day=s.day,
                customer=s.customer,
                product=s.product,
                quantity=s.quantity,
                unit_price=float(s.unit_price),
                freight=float(s.freight),
                received=float(s.received),
                for_me=s.for_me,
                note=s.note,
                order_id=s.order_id,
                orders=[
                    ResaleSaleOrderOut(order_id=p.order_id, units=p.units, chosen=p.chosen)
                    for p in report.parts
                    if p.sale.id == s.id
                ],
            )
            for s in [*reversed(report.next_sales), *report.sales]
        ],
    )
