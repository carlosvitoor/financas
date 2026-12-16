"""Simulação (com o contrato registrado, ou com a meta do Apartamento) e acompanhamento das amortizações."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.analise.apartamento.api import build_apartment
from financas.analise.financiamento.domain import Contract, Paid, Run, Tracking, plan_extras, run, track
from financas.analise.financiamento.store import FinancingStore
from financas.core import money
from financas.core.errors import AppError, InvalidFileError
from financas.trabalho.api import fgts_service

ZERO = Decimal(0)


class InvalidInputError(InvalidFileError):
    """Valor digitado na tela que não dá para usar (responde 400 com a mensagem)."""

    code = "invalid_input"


@dataclass(frozen=True)
class Sim:
    amount: Decimal
    rate_year: Decimal
    term: int
    yearly: Decimal
    fgts_every: int
    fgts_amount: Decimal
    base: Run
    plan: Run


@dataclass
class Report:
    sim: Sim | None
    track: Tracking | None
    contract: Contract | None
    paid: list[Paid]
    problems: list[str] = field(default_factory=list)


def store_of(ctx) -> FinancingStore:
    return FinancingStore(ctx.data_file("financiamento"))


def parse(text: str, what: str) -> Decimal:
    try:
        value = money.parse_money(text)
    except ValueError:
        raise InvalidInputError(f"{what} inválido: {text!r}.") from None
    if value <= 0:
        raise InvalidInputError(f"{what} precisa ser maior que zero.")
    return value


def _fgts_deposit(ctx) -> Decimal:
    try:
        return fgts_service(ctx).report().regular_deposit or ZERO
    except AppError:
        return ZERO


def build(ctx, today: date, yearly: Decimal | None = None) -> Report:
    cfg = ctx.settings.apartamento
    store = store_of(ctx)
    contract, paid = store.contract(), store.paid()
    problems: list[str] = []
    if contract:
        amount, rate, term = contract.amount, contract.rate_year, contract.months
    else:
        target = build_apartment(ctx, today).target
        if target is None:
            return Report(None, None, None, paid, ["Sem meta: defina o apartamento na aba Apartamento."])
        amount, rate, term = target.loan.amount, target.terms.rate_year, target.terms.months
    yearly = cfg.yearly_extra if yearly is None else yearly
    fgts_amount = _fgts_deposit(ctx) * cfg.fgts_every
    extras = plan_extras(term, yearly, cfg.fgts_every, fgts_amount)
    sim = Sim(
        amount,
        rate,
        term,
        yearly,
        cfg.fgts_every,
        fgts_amount,
        run(amount, rate, term),
        run(amount, rate, term, extras),
    )
    return Report(sim, track(contract, paid, today) if contract else None, contract, paid, problems)


def save_contract(ctx, day: date, amount: str, rate_pct: str, months: int) -> Report:
    if months <= 0:
        raise InvalidInputError("O prazo precisa ser maior que zero.")
    rate = parse(rate_pct, "Juros") / 100
    store_of(ctx).save_contract(Contract(day, parse(amount, "Valor financiado"), rate, months))
    return build(ctx, date.today())


def add_paid(ctx, day: date, amount: str) -> Report:
    if store_of(ctx).contract() is None:
        raise InvalidInputError("Registre o contrato antes da primeira amortização.")
    store_of(ctx).add(Paid(day, parse(amount, "Valor")))
    return build(ctx, date.today())


def remove_paid(ctx, index: int) -> Report:
    store_of(ctx).remove(index)
    return build(ctx, date.today())
