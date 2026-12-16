from __future__ import annotations

from financas.core.money import to_float
from financas.gastos.resumo.domain import Month
from financas.gastos.resumo.schemas import CategoryOut, GastosOut, GroupOut, MonthOut


def present_gastos(months: list[Month]) -> GastosOut:
    return GastosOut(
        months=[
            MonthOut(
                competence=m.competence,
                total=to_float(m.total),
                previous=to_float(m.previous) if m.previous is not None else None,
                read_until=m.read_until,
                complete=m.complete,
                groups=[
                    GroupOut(
                        name=g.name,
                        total=to_float(g.total),
                        count=g.count,
                        previous=to_float(g.previous) if g.previous is not None else None,
                        categories=[
                            CategoryOut(name=c.name, total=to_float(c.total), count=c.count) for c in g.categories
                        ],
                    )
                    for g in m.groups
                ],
            )
            for m in months
        ]
    )
