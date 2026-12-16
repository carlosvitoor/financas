from __future__ import annotations

from financas.core.money import to_float
from financas.gastos.economizar.domain import Report
from financas.gastos.economizar.schemas import EconomizarOut, MonthSpendOut, PlaceOut


def present_economizar(r: Report) -> EconomizarOut:
    return EconomizarOut(
        configured=bool(r.places),
        since=r.since,
        until=r.until,
        places=[
            PlaceOut(
                name=p.name,
                months=[
                    MonthSpendOut(
                        competence=m.competence,
                        total=to_float(m.total),
                        count=m.count,
                        first=m.first,
                        last=m.last,
                        partial=m.partial,
                    )
                    for m in p.months
                ],
                total=to_float(p.total),
                count=p.count,
                pace=to_float(p.pace),
                ticket=to_float(p.ticket),
            )
            for p in r.places
        ],
        total_pace=to_float(r.total_pace),
    )
