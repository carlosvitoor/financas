"""Do resultado do serviço para o formato da API (schemas.py)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal

from financas.core.money import brl, to_float
from financas.core.payroll import BusinessCalendar
from financas.gastos.beneficios.api import BenefitFixed, present_benefit_fixed
from financas.gastos.fixas.schemas import (
    CandidateOut,
    FixedOut,
    GroupOut,
    InsightOut,
    ParcelOut,
    PayerOut,
    SummaryOut,
)
from financas.gastos.fixas.service import FixedReport

D = Decimal
HEAVY_PCT = 60  # fixas + parcelas acima disso do salário: atenção
WATCH_PCT = 40
ENDING_SOON = 3  # parcelas que acabam em até 3 meses


def _groups(items, key) -> list[GroupOut]:
    acc: dict[str, list] = defaultdict(list)
    for i in items:
        acc[key(i)].append(i)
    rows = [GroupOut(label=k, value=to_float(sum((i.monthly for i in v), D(0))), count=len(v)) for k, v in acc.items()]
    return sorted(rows, key=lambda g: -g.value)


def present(
    r: FixedReport, benefit: Sequence[BenefitFixed] = (), calendar: BusinessCalendar | None = None
) -> SummaryOut:
    active = [i for i in r.items if not i.hidden]
    fixed = sum((i.monthly for i in active), D(0))
    parcels_month = sum((p.amount for p in r.parcels), D(0))
    share = (fixed + parcels_month) / r.salary_month if r.salary_month else None

    insights: list[InsightOut] = []
    if share is not None:
        pct = share * 100
        insights.append(
            InsightOut(
                tone="warn" if pct > HEAVY_PCT else ("info" if pct > WATCH_PCT else "ok"),
                title=f"Fixas + parcelas levam {pct:.0f}% do salário",
                detail=f"{brl(fixed + parcels_month)} por mês contra um salário típico de {brl(r.salary_month)}. "
                "Uma referência comum é deixar as despesas fixas abaixo de 50% da renda.",
            )
        )
    housing = [i for i in active if i.category == "Moradia"]
    if housing:
        total = sum((i.monthly for i in housing), D(0))
        detail = " + ".join(f"{i.name} {brl(i.monthly)}" for i in housing)
        if r.salary_month:
            detail += f" = {total / r.salary_month * 100:.0f}% do salário (referência: até 30%)."
        insights.append(InsightOut(tone="info", title=f"Moradia: {brl(total)}/mês", detail=detail))
    subs = [i for i in active if i.category == "Assinaturas"]
    if subs:
        total = sum((i.monthly for i in subs), D(0))
        insights.append(
            InsightOut(
                tone="info",
                title=f"Assinaturas: {brl(total)}/mês ({brl(total * 12)}/ano)",
                detail=", ".join(i.name for i in subs) + ". Vale revisar se ainda usa todas.",
            )
        )
    if r.parcels:
        soon = [p for p in r.parcels if p.remaining <= ENDING_SOON]
        if soon:
            freed = sum((p.amount for p in soon), D(0))
            insights.append(
                InsightOut(
                    tone="ok",
                    title=f"Em até 3 meses, {brl(freed)}/mês de parcelas acabam",
                    detail=", ".join(f"{p.name} ({p.ends[5:]}/{p.ends[:4]})" for p in soon[:4]) + ".",
                )
            )
    benefit_items = present_benefit_fixed(benefit, r.today, calendar) if calendar else []
    return SummaryOut(
        today=r.today,
        benefit_items=benefit_items,
        benefit_month=to_float(sum((f.monthly for f in benefit), D(0))),
        fixed_month=to_float(fixed),
        parcels_month=to_float(parcels_month),
        salary_month=to_float(r.salary_month) if r.salary_month else None,
        share=float(round(share * 100, 1)) if share is not None else None,
        items=[
            FixedOut(
                id=i.id,
                name=i.name,
                category=i.category,
                origins=list(i.origins),
                hows=list(i.hows),
                payers=[PayerOut(id=a, name=b, origin=c) for a, b, c in i.payers],
                monthly=to_float(i.monthly),
                months=i.months,
                window=i.window,
                last_day=i.last_day,
                source=i.source,
                hidden=i.hidden,
                history=[to_float(v) for v in i.history],
                low=to_float(min(v for v in i.history if v > 0)) if any(v > 0 for v in i.history) else None,
                high=to_float(max(i.history)) if any(v > 0 for v in i.history) else None,
            )
            for i in r.items
        ],
        parcels=[
            ParcelOut(**{**p.__dict__, "amount": to_float(p.amount), "remaining_total": to_float(p.remaining_total)})
            for p in r.parcels
        ],
        candidates=[CandidateOut(**{**c.__dict__, "total": to_float(c.total)}) for c in r.candidates],
        names=r.names,
        months=r.months,
        by_category=_groups(active, lambda i: i.category),
        by_origin=_groups(active, lambda i: " / ".join(i.origins)),
        insights=insights,
        problems=r.problems,
    )
