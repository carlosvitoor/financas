"""Do resultado do serviço para o formato da API (schemas.py)."""

from __future__ import annotations

from decimal import Decimal

from financas.core.categorias import ENTRADA, SAIDA
from financas.core.money import to_float
from financas.gastos.categorias.schemas import (
    CategoryOut,
    GroupOut,
    PendingOut,
    SummaryOut,
)
from financas.gastos.categorias.service import Report

D = Decimal


def present(r: Report) -> SummaryOut:
    groups = []
    for direction in (SAIDA, ENTRADA):
        for group, names in r.tax.options(direction):
            cats = []
            for name in names:
                c = r.tax.categories[(direction, name)]
                u = r.usage.get((direction, name))
                examples = sorted(u.names.items(), key=lambda kv: -kv[1])[:4] if u else []
                cats.append(
                    CategoryOut(
                        name=name,
                        group=group,
                        direction=direction,
                        custom=c.custom,
                        words=list(c.words),
                        automatic=bool(c.patterns),
                        total=to_float(u.total) if u else 0.0,
                        count=u.count if u else 0,
                        examples=[n for n, _ in examples],
                    )
                )
            groups.append(
                GroupOut(
                    group=group,
                    direction=direction,
                    total=to_float(sum((D(str(c.total)) for c in cats), D(0))),
                    categories=cats,
                )
            )
    return SummaryOut(
        year=r.year,
        groups=groups,
        pending=[
            PendingOut(
                source=p.source,
                key=p.key,
                direction=p.direction,
                name=p.name,
                origin=p.origin,
                category=p.category,
                total=to_float(p.total),
                count=p.count,
            )
            for p in r.pending
        ],
        classified_share=to_float(r.classified_share * 100) if r.classified_share is not None else None,
        saida_groups=[{"group": g, "categories": n} for g, n in r.tax.options(SAIDA)],
        entrada_groups=[{"group": g, "categories": n} for g, n in r.tax.options(ENTRADA)],
        problems=r.problems,
    )
