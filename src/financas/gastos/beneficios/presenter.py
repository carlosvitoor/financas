from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from financas.core.money import to_float
from financas.core.payroll import BusinessCalendar
from financas.gastos.beneficios.domain import LABELS, Benefit, BenefitFixed, MonthUse
from financas.gastos.beneficios.schemas import (
    BeneficiosOut,
    BenefitCategoryOut,
    BenefitFixedOut,
    ChargeOut,
    MonthUseOut,
    SlotOut,
)


def present_beneficios(  # noqa: PLR0913 - cada peça vem pronta da rota
    benefit: Benefit | None,
    name: str,
    next_credit: date,
    fixed: Sequence[BenefitFixed],
    uses: Sequence[MonthUse],
    today: date,
    calendar: BusinessCalendar,
) -> BeneficiosOut:
    return BeneficiosOut(
        configured=benefit is not None,
        name=benefit.name if benefit else name,
        total=to_float(benefit.total) if benefit else 0,
        next_credit=next_credit,
        fixed=present_benefit_fixed(fixed, today, calendar),
        fixed_month=to_float(sum((f.monthly for f in fixed), Decimal(0))),
        months=[
            MonthUseOut(
                competence=u.competence,
                credit_day=u.credit_day,
                slots=[
                    SlotOut(
                        id=x.id,
                        label=x.label,
                        credit=to_float(x.credit),
                        charges=[ChargeOut(name=c.name, amount=to_float(c.amount)) for c in x.charges],
                        left=to_float(x.left),
                        sources=list(x.sources),
                    )
                    for x in u.slots
                ],
                left=to_float(u.left),
            )
            for u in uses
        ],
        categories=[
            BenefitCategoryOut(
                id=c.id,
                label=c.label,
                monthly=to_float(c.monthly),
                destinations=[LABELS[d] for d in c.destinations],
            )
            for c in (benefit.categories if benefit else ())
        ],
    )


def present_benefit_fixed(
    items: Sequence[BenefitFixed], today: date, calendar: BusinessCalendar
) -> list[BenefitFixedOut]:
    """Despesas fixas pagas com o cartão de benefícios (a mesma apresentação em Benefícios e em Fixas)."""
    return [
        BenefitFixedOut(
            name=f.name,
            category=f.label,
            amount=to_float(f.amount),
            every=f.every,
            monthly=to_float(f.monthly),
            next_due=f.next_due(today, calendar),
        )
        for f in items
    ]
