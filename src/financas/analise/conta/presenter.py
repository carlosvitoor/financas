"""Do mês montado (domain.py) para o formato da API (schemas.py)."""

from __future__ import annotations

from financas.analise.conta.domain import Line, Totals
from financas.analise.conta.schemas import (
    CategoryGroupOut,
    ChangeOut,
    ContaOut,
    ElsewhereOut,
    LineOut,
    PersonOut,
    SubjectOut,
    TotalsOut,
)
from financas.analise.conta.service import View
from financas.core.money import to_float

BUSINESS = "Negócios"
HOW = {
    "PIX ENVIADO": "Pix",
    "PIX RECEBIDO": "Pix",
    "PAGAMENTO DE PIX QR CODE": "Pix (QR code)",
    "DÉBITO AUTOMÁTICO": "Débito automático",
    "PAGAMENTO DE BOLETO": "Boleto",
    "PAGAMENTO DE IMPOSTO": "Imposto",
}


def _line(x: Line) -> LineOut:
    m = x.move
    return LineOut(
        id=x.id,
        day=m.entry.day,
        name=m.name,
        key=m.key,
        direction=m.direction,
        amount=to_float(m.value),
        category=m.category,
        subject=x.subject,
        how=HOW.get(m.entry.kind.upper(), m.entry.kind.capitalize()),
        business=x.subject == BUSINESS,
        marked=x.marked,
    )


def _totals(t: Totals | None) -> TotalsOut | None:
    if t is None:
        return None
    return TotalsOut(
        went_out=to_float(t.went_out),
        came_in=to_float(t.came_in),
        pix_out=to_float(t.pix_out),
        debits=to_float(t.debits),
    )


def _elsewhere(values: dict) -> list[ElsewhereOut]:
    return [ElsewhereOut(screen=k, value=to_float(v)) for k, v in sorted(values.items(), key=lambda kv: -kv[1])]


def present(v: View) -> ContaOut:
    r = v.report
    options = {
        "out_options": [CategoryGroupOut(group=g, categories=c) for g, c in v.options_out],
        "in_options": [CategoryGroupOut(group=g, categories=c) for g, c in v.options_in],
    }
    if r is None:
        return ContaOut(
            today=v.today, month=None, months=[], previous_month=None, statement_until=v.statement_until, until=None,
            totals=None, before=None, out_subjects=[], in_subjects=[], people=[], changes=[], uncategorized=[],
            marked=[], elsewhere_out=[], elsewhere_in=[], problems=v.problems, **options,
        )  # fmt: skip
    subjects = lambda items: [  # noqa: E731
        SubjectOut(
            name=s.name,
            direction=s.direction,
            value=to_float(s.value),
            previous=to_float(s.previous),
            count=len(s.lines),
            lines=[_line(x) for x in s.lines],
        )
        for s in items
    ]
    return ContaOut(
        today=v.today,
        month=r.month,
        months=r.months,
        previous_month=r.previous_month,
        statement_until=v.statement_until,
        until=r.until,
        totals=_totals(r.totals),
        before=_totals(r.before),
        out_subjects=subjects(r.out_subjects),
        in_subjects=subjects(r.in_subjects),
        people=[
            PersonOut(
                name=p.name,
                key=p.key,
                sent=to_float(p.sent),
                received=to_float(p.received),
                count=len(p.lines),
                lines=[_line(x) for x in sorted(p.lines, key=lambda x: x.day, reverse=True)],
            )
            for p in r.people
        ],
        changes=[
            ChangeOut(tone=c.tone, title=c.title, detail=c.detail, subject=c.subject, direction=c.direction)
            for c in r.changes
        ],
        uncategorized=[_line(x) for x in r.uncategorized],
        marked=[_line(x) for x in r.marked],
        elsewhere_out=_elsewhere(r.elsewhere_out),
        elsewhere_in=_elsewhere(r.elsewhere_in),
        problems=v.problems,
        **options,
    )
