"""Do Painel montado (domain.py) para o formato da API (schemas.py)."""

from __future__ import annotations

from financas.analise.painel.domain import Panel, Part
from financas.analise.painel.schemas import PanelOut, PartOut, ReadingOut
from financas.core.money import to_float


def _part(x: Part) -> PartOut:
    return PartOut(label=x.label, done=to_float(x.done), coming=to_float(x.coming))


def present(p: Panel, problems: list[str]) -> PanelOut:
    return PanelOut(
        today=p.today,
        month=p.month,
        months=p.months,
        future=p.future,
        current=p.current,
        goal_save=to_float(p.goals.save),
        goal_cap=to_float(p.goals.cap),
        came_in=to_float(p.came_in),
        went_out=to_float(p.went_out),
        coming_in=to_float(p.coming_in),
        coming_out=to_float(p.coming_out),
        saved=to_float(p.saved),
        expected=to_float(p.expected),
        in_parts=[_part(x) for x in p.in_parts],
        out_parts=[_part(x) for x in p.out_parts],
        card_personal=to_float(p.card_personal),
        account_out=to_float(p.account_out),
        cap_used=to_float(p.cap_used),
        card_open=p.card_open,
        readings=[ReadingOut(tone=r.tone, title=r.title, detail=r.detail, screen=r.screen) for r in p.readings],
        problems=problems,
    )
