"""Formato da API do Início."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class SpendNowOut(BaseModel):
    start: date  # período: do adiantamento até a véspera do próximo
    end: date
    upcoming: bool  # o período ainda não começou
    budget: float  # dia a dia do plano
    spent: float  # gasto do dia a dia no período, até `read_until`
    left: float
    read_until: date | None  # último dia lido nas fontes do dia a dia
    card: str | None  # cartão do dia a dia (None: cartões e conta juntos)
    live_day: date | None = None  # dia da fatura aberta informada que entrou no gasto


class SaveNowOut(BaseModel):
    competence: str
    goal: float
    saved: float | None  # None: o extrato do mês ainda não chegou
    next_day: date | None  # próxima ida ao cofrinho
    next_label: str | None
    next_amount: float | None


class HomeGoalOut(BaseModel):
    now: float | None  # cofrinho + FGTS hoje (a mesma fonte de todas as telas)
    savings: float | None  # cofrinho hoje
    fgts: float | None  # FGTS hoje
    target: float | None  # no fim do plano
    target_month: str


class EventOut(BaseModel):
    day: date
    label: str
    amount: float  # + entra, - sai
    kind: str


class PaidOut(BaseModel):
    competence: str
    value: float


class StepOut(BaseModel):
    day: date
    label: str
    amount: float  # + entra, - sai (fatura do cartão do dia a dia: estimada)
    regular: bool  # adiantamento ou folha
    detail: str  # de onde vem o valor
    fixed_id: str | None  # conta fixa: id nas Despesas fixas
    paid: list[PaidOut]  # conta fixa: o que já foi pago, mês a mês
    payers: list[str]  # conta fixa: para quem e por onde
    save: float  # entrada: mandar ao cofrinho
    keep: float  # entrada: deixar na conta
    withdraw: float  # saída: tirar do cofrinho para pagar
    covers: list[str]  # contas até a próxima folha que o dinheiro deixado na conta paga
    top_up: float  # o resto do que fica: completa as contas depois de `top_up_after`
    top_up_after: str


class CashOut(BaseModel):
    account: float  # saldo da conta pelo último extrato
    savings: float | None  # cofrinho
    steps: list[StepOut]


class PendingOut(BaseModel):
    text: str
    link: str  # id da tela onde resolver


class InicioOut(BaseModel):
    today: date
    spend: SpendNowOut | None
    save: SaveNowOut | None
    home: HomeGoalOut | None
    events: list[EventOut]
    cash: CashOut
    pending: list[PendingOut]
