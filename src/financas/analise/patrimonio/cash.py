"""O que fazer com cada dinheiro que cai (cálculo puro): quanto vai para o cofrinho, quanto fica na conta.

Única regra do sistema para isso: o Início mostra a lista e o Plano usa a mesma no mês de hoje.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class Flow:
    """Uma entrada (+) ou saída (-) prevista na conta. `regular`: adiantamento ou folha (pagam as contas)."""

    day: date
    label: str
    amount: Decimal
    regular: bool = False
    detail: str = ""  # de onde vem o valor
    fixed_id: str | None = None  # conta fixa: id nas Despesas fixas (para dizer que não é fixa)
    paid: tuple[tuple[str, Decimal], ...] = ()  # conta fixa: (mês AAAA-MM, valor) do que já foi pago
    payers: tuple[str, ...] = ()  # conta fixa: para quem e por onde


@dataclass(frozen=True)
class Step:
    """Entrada: quanto mandar ao cofrinho e quanto deixar na conta (e para quê). Saída: quanto tirar do cofrinho."""

    flow: Flow
    save: Decimal = ZERO
    keep: Decimal = ZERO
    withdraw: Decimal = ZERO
    covers: tuple[str, ...] = ()  # contas até a próxima folha que o dinheiro deixado paga
    top_up: Decimal = ZERO  # o resto do que fica: completa as contas depois de `top_up_after`
    top_up_after: str = ""


def _peak(after: Sequence[Flow]) -> tuple[Decimal, int]:
    """O maior buraco que as próximas saídas abrem, contando só com adiantamento e folha para cobrir
    (13º, banco de horas e vendas vão inteiros para o cofrinho). (buraco, posição em que ele acontece)"""
    run, peak, at = ZERO, ZERO, -1
    for i, f in enumerate(after):
        if f.amount < 0 or f.regular:
            run -= f.amount
        if run > peak:
            peak, at = run, i
    return peak, at


def plan_cash(balance: Decimal, flows: Sequence[Flow]) -> list[Step]:
    """Conta sempre perto de zero: de cada entrada, fica só o que as contas até a próxima folha pedem; o resto vai
    para o cofrinho. Se uma conta não couber, sai do cofrinho no dia dela."""
    flows = sorted(flows, key=lambda f: (f.day, f.amount < 0))
    out: list[Step] = []
    for i, f in enumerate(flows):
        if f.amount < 0:
            balance += f.amount
            take = -balance if balance < 0 else ZERO
            balance += take
            out.append(Step(f, withdraw=take))
            continue
        after = flows[i + 1 :]
        peak, at = _peak(after)
        keep = min(f.amount, max(ZERO, peak - balance))
        balance += keep
        step = Step(f, save=f.amount - keep, keep=keep)
        if keep:
            step = _covers(step, after[: at + 1])
        out.append(step)
    return out


def _covers(step: Step, ahead: Sequence[Flow]) -> Step:
    """Para que fica o dinheiro na conta: as contas até a próxima folha e, se sobrar, o que completa as de depois."""
    names: list[str] = []
    first = ZERO
    for f in ahead:
        if f.amount > 0 and f.regular:
            rest = step.keep - min(first, step.keep)
            return replace(
                step, covers=tuple(names), top_up=rest, top_up_after=f"{f.label} {f.day:%d/%m}" if rest else ""
            )
        if f.amount < 0:
            names.append(f"{f.label} {f.day:%d/%m}")
            first -= f.amount
    return replace(step, covers=tuple(names))
