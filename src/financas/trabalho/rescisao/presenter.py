from __future__ import annotations

from financas.core.money import to_float
from financas.trabalho.rescisao.domain import Termination
from financas.trabalho.rescisao.schemas import LineOut, OptionOut, RescisaoOut


def present_rescisao(t: Termination) -> RescisaoOut:
    return RescisaoOut(
        today=t.today,
        admission=t.admission,
        service_years=t.service_years,
        service_months=t.service_months,
        pay_until=t.pay_until,
        salary=to_float(t.salary),
        thirteenth_averages=to_float(t.thirteenth_averages),
        vacation_averages=to_float(t.vacation_averages),
        vacation_period_start=t.vacation_period_start,
        fgts_balance=to_float(t.fgts.balance),
        fgts_pending=to_float(t.fgts.pending),
        bank_hours=to_float(t.bank_hours),
        options=[
            OptionOut(
                id=o.id,
                title=o.title,
                lines=[
                    LineOut(label=x.label, earning=to_float(x.earning), deduction=to_float(x.deduction), taxed=x.taxed)
                    for x in o.lines
                ],
                gross=to_float(o.gross),
                deductions=to_float(o.deductions),
                net=to_float(o.net),
                notice_days=o.notice_days,
                contract_end=o.contract_end,
                fgts_deposit=to_float(o.fgts_deposit),
                fgts_total=to_float(o.fgts_total),
                fgts_fine=to_float(o.fgts_fine),
                fgts_withdraw=to_float(o.fgts_withdraw),
                net_if_waived=to_float(o.net_if_waived) if o.net_if_waived is not None else None,
            )
            for o in t.options
        ],
        warnings=t.warnings,
    )
