from __future__ import annotations

from decimal import Decimal

from financas.analise.apartamento.domain import loan_for
from financas.analise.apartamento.schemas import ApartamentoOut, LoanOut, MonthOut, TargetOut
from financas.analise.apartamento.service import Report
from financas.core.money import to_float

TEN_K = Decimal(10000)


def present_apartamento(r: Report) -> ApartamentoOut:
    t = r.target
    target = None
    if t is not None:
        loan = t.loan
        smaller = loan_for(max(loan.amount - TEN_K, Decimal(0)), t.terms)
        target = TargetOut(
            price=to_float(t.terms.price),
            rate_year=float(t.terms.rate_year),
            term=t.terms.months,
            gross=to_float(t.gross),
            max_payment=to_float(t.max_payment),
            insurance=to_float(t.terms.insurance),
            loan=LoanOut(
                amount=to_float(loan.amount),
                payment=to_float(loan.payment),
                first_interest=to_float(loan.first_interest),
                first_principal=to_float(loan.first_principal),
                total_interest=to_float(loan.total_interest),
            ),
            down=to_float(t.down),
            costs=to_float(t.costs),
            needed=to_float(t.needed),
            ready=t.ready,
            months=[
                MonthOut(
                    competence=m.competence, savings=to_float(m.savings), fgts=to_float(m.fgts), total=to_float(m.total)
                )
                for m in t.months
            ],
            per_10k=to_float(loan.payment - smaller.payment),
        )
    return ApartamentoOut(
        target=target,
        housing_now=to_float(r.housing_now),
        rent_now=to_float(r.rent_now),
        condo_after=to_float(r.condo_after),
        saving_now=to_float(r.saving_now),
        savings_today=to_float(r.savings_today) if r.savings_today is not None else None,
        fgts_today=to_float(r.fgts_today) if r.fgts_today is not None else None,
        problems=r.problems,
    )
