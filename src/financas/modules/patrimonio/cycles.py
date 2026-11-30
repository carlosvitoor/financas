"""Caixa pelo calendário do salário (cálculo puro, sem ler arquivo nenhum).

Cada período vai do adiantamento até a véspera do próximo; o adiantamento e a folha dele pagam as
contas que vencem nele. O que não cabe sai do cofrinho no dia do vencimento; o que sobra é o teto
para o dia a dia. Extras (13º, férias, PLR) não entram no teto: voltam para o cofrinho.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum

D = Decimal


class Pay(str, Enum):
    ADVANCE = "adiantamento"     # dia 15
    PAYROLL = "folha"            # fim do mês
    EXTRA = "extra"              # 13º, férias, PLR: não entra no teto


@dataclass
class Event:
    day: date
    label: str
    amount: Decimal              # + entra, - sai
    kind: str                    # "salário" | "fatura" | "conta fixa" | "cofrinho"
    detail: str = ""
    pay: Pay | None = None       # salário: adiantamento, folha ou extra


@dataclass
class Cycle:
    """Do dia do adiantamento (15) até a véspera do próximo: adiantamento + folha pagam as contas desse período."""
    start: date
    end: date
    salary: list[Event]           # o salário que abre o ciclo
    extras: list[Event]           # 13º, férias...: não entram no teto, voltam para o cofrinho
    bills: list[Event]            # faturas e contas fixas que vencem no ciclo
    opening: Decimal = D(0)       # saldo da conta que já estava lá (só no primeiro ciclo)
    from_previous: Decimal = D(0) # guardado no ciclo anterior para este
    to_next: Decimal = D(0)       # guardar deste ciclo para o próximo (que não fecha sozinho)
    withdrawals: list[Event] = field(default_factory=list)
    room: Decimal = D(0)          # teto para o dia a dia e compras novas
    savings_end: Decimal = D(0)

    @property
    def income(self) -> Decimal:
        return sum((e.amount for e in self.salary), D(0))

    @property
    def bills_total(self) -> Decimal:
        return -sum((e.amount for e in self.bills), D(0))

    @property
    def keep(self) -> Decimal:
        """Quanto segurar do adiantamento para as contas que vencem depois da folha."""
        need = D(0)
        for pay in self.salary[1:]:
            later_bills = -sum((b.amount for b in self.bills if b.day >= pay.day), D(0))
            later_income = sum((e.amount for e in self.salary if e.day >= pay.day), D(0))
            need = max(need, later_bills - later_income)
        return need

    @property
    def withdraw(self) -> Decimal:
        return sum((e.amount for e in self.withdrawals), D(0))


def _regular(e: Event) -> bool:
    return e.pay in (Pay.ADVANCE, Pay.PAYROLL)


def cycles(events: list[Event], opening: Decimal, savings: Decimal, after: date, until: date) -> list[Cycle]:
    """Divide o caixa pelos dias de salário e calcula o teto de cada ciclo.

    teto = salário do ciclo - contas do ciclo - o que precisa guardar para o próximo ciclo (quando o
    salário dele não cobre as contas dele). Se ainda faltar, sai do cofrinho, no dia do vencimento.
    """
    paydays = sorted({e.day for e in events if e.pay is Pay.ADVANCE})
    starts = ([after + timedelta(days=1)] if not paydays or paydays[0] > after + timedelta(days=1) else []) + paydays
    out: list[Cycle] = []
    for i, start in enumerate(starts):
        if start > until:
            break
        end = starts[i + 1] - timedelta(days=1) if i + 1 < len(starts) else until
        inside = [e for e in events if start <= e.day <= end]
        out.append(Cycle(start, end, [e for e in inside if _regular(e)],
                         [e for e in inside if e.pay is Pay.EXTRA],
                         sorted((e for e in inside if e.amount < 0), key=lambda e: e.day)))
    if not out:
        return out
    out[0].opening = opening
    room = [c.opening + c.income - c.bills_total for c in out]
    for i in range(len(out) - 1, 0, -1):   # o ciclo que não fecha pede ao anterior
        if room[i] < 0 and room[i - 1] > 0:
            move = min(-room[i], room[i - 1])
            room[i - 1] -= move
            room[i] += move
            out[i - 1].to_next += move
            out[i].from_previous += move
    cofre = savings
    for i, c in enumerate(out):
        available = c.opening + c.income + c.from_previous
        for b in c.bills:
            available += b.amount
            if available < 0:   # o vencimento não cabe: tira do cofrinho antes de pagar
                take = -available
                available = D(0)
                cofre -= take
                c.withdrawals.append(Event(b.day, "Tirar do cofrinho", take, "cofrinho", f"para pagar {b.label}"))
        c.room = max(room[i], D(0))
        cofre += sum((e.amount for e in c.extras), D(0))
        c.savings_end = cofre
    return out
