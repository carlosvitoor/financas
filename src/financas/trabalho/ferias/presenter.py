from __future__ import annotations

from financas.core.money import to_float
from financas.trabalho.ferias.domain import VacationPlan
from financas.trabalho.ferias.schemas import AverageItemOut, FeriasOut, LastVacationOut, LineOut, ScenarioOut


def present_ferias(plan: VacationPlan) -> FeriasOut:
    last = plan.last
    return FeriasOut(
        today=plan.today,
        accrual_start=plan.accrual_start,
        accrual_end=plan.accrual_end,
        earliest=plan.earliest,
        deadline=plan.deadline,
        sell_request_until=plan.sell_request_until,
        allowed_starts=plan.allowed_starts,
        start=plan.start,
        salary=to_float(plan.salary),
        averages=to_float(plan.averages),
        average_items=[
            AverageItemOut(competence=i.competence, value=to_float(i.value), projected=i.projected)
            for i in plan.average_items
        ],
        pay_advance_days=plan.pay_advance_days,
        scenarios=[
            ScenarioOut(
                id=s.id,
                title=s.title,
                days_off=s.days_off,
                sold_days=s.sold_days,
                lines=[
                    LineOut(label=x.label, earning=to_float(x.earning), deduction=to_float(x.deduction))
                    for x in s.lines
                ],
                gross=to_float(s.gross),
                deductions=to_float(s.deductions),
                net=to_float(s.net),
                leave_start=s.leave_start,
                leave_end=s.leave_end,
                return_day=s.return_day,
                pay_day=s.pay_day,
                latest_start=s.latest_start,
            )
            for s in plan.scenarios
        ],
        last=LastVacationOut(
            paid_on=last.paid_on,
            net=to_float(last.net),
            leave_start=last.leave_start,
            leave_end=last.leave_end,
            days_off=last.days_off,
            sold_days=last.sold_days,
        )
        if last
        else None,
        warnings=plan.warnings,
    )
