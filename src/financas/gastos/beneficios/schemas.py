"""Formato da API do Cartão de benefícios."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class BenefitCategoryOut(BaseModel):
    id: str
    label: str
    monthly: float  # crédito por mês (zero: só o que você mover para ela)
    destinations: list[str]  # nomes das categorias para onde o saldo pode ir


class BenefitFixedOut(BaseModel):
    """Despesa fixa paga com o cartão de benefícios (fora dos totais: não sai da conta)."""

    name: str
    category: str  # nome da categoria do cartão que paga
    amount: float  # valor de cada pagamento
    every: int  # a cada quantos meses
    monthly: float  # valor por mês (pagamento ÷ meses)
    next_due: date | None  # próximo pagamento, quando tem dia certo


class ChargeOut(BaseModel):
    name: str
    amount: float


class SlotOut(BaseModel):
    """Uma categoria num mês."""

    id: str
    label: str
    credit: float  # o que cai nela
    charges: list[ChargeOut]  # contas fixas pagas com ela no mês
    left: float  # o que sobra (negativo: precisa vir de outra categoria)
    sources: list[str]  # de onde pode vir saldo


class MonthUseOut(BaseModel):
    competence: str  # mês em que o saldo é usado
    credit_day: date  # quando caiu o crédito usado neste mês
    slots: list[SlotOut]
    left: float  # sobra somando as categorias


class BeneficiosOut(BaseModel):
    configured: bool  # False: nenhum crédito em config/settings.json → beneficio.monthly
    name: str
    total: float  # crédito por mês, somando as categorias
    next_credit: date  # último dia útil do mês (a sexta antes, se for segunda)
    categories: list[BenefitCategoryOut]
    fixed: list[BenefitFixedOut]  # despesas fixas pagas com o cartão (as mesmas das Despesas fixas)
    fixed_month: float
    months: list[MonthUseOut]  # do mês atual em diante
