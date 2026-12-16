"""Caso de uso: faturas + suas categorias + seu teto -> a gestão do cartão (gestao.py faz as contas)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from financas.core.categorias import SAIDA, Taxonomy
from financas.core.errors import AppError
from financas.core.money import parse_money, to_float
from financas.gastos.cartoes.analysis import Spend, categorize, display_names
from financas.gastos.cartoes.categories import UNCATEGORIZED, CategoryStore
from financas.gastos.cartoes.gestao import Budget, BudgetStore, Management, build
from financas.gastos.cartoes.repository import StatementRepository
from financas.gastos.cartoes.schemas import (
    CardMonthOut,
    CardOut,
    CategoryGroupOut,
    CategoryLineOut,
    CommitmentOut,
    CutOut,
    EndingOut,
    MerchantRowOut,
    SubscriptionOut,
    SummaryOut,
    TransactionOut,
)

D = Decimal


class BudgetError(AppError):
    code = "invalid_budget"
    http_status = 422


def _uncategorized(spends: list[Spend], names: dict[str, str]) -> list[MerchantRowOut]:
    groups: dict[str, list[Spend]] = defaultdict(list)
    for sp in spends:
        if sp.txn.kind != "iof" and sp.category == UNCATEGORIZED:
            groups[sp.txn.merchant].append(sp)
    rows = [
        MerchantRowOut(
            merchant=m,
            name=names.get(m, m),
            count=len(items),
            total=to_float(sum((sp.txn.amount for sp in items), D(0))),
        )
        for m, items in groups.items()
    ]
    return sorted(rows, key=lambda r: r.total, reverse=True)


class CartoesService:
    def __init__(
        self,
        repository: StatementRepository,
        store: CategoryStore,
        today: date,
        tax: Taxonomy | None = None,
        budget: BudgetStore | None = None,
    ) -> None:
        self._tax = tax or Taxonomy.load()
        self._repository = repository
        self._store = store
        self._budget = budget
        self._today = today

    def set_category(self, merchant: str, category: str | None) -> str:
        name = " ".join((category or "").split())
        self._store.save(merchant, name or None)
        return name or ""

    def add_statement(self, content: bytes):
        return self._repository.add(content)

    def set_budget(self, category: str | None, value: str | None) -> tuple[str | None, Decimal | None]:
        """Teto total (categoria None) ou de uma categoria; valor vazio tira o teto."""
        if self._budget is None:
            raise BudgetError("Sem lugar para guardar o teto.")
        name = " ".join((category or "").split()) or None
        amount = None
        if value is not None and str(value).strip():
            try:
                amount = parse_money(value)
            except ValueError as error:
                raise BudgetError(f"Teto: {error}") from None
            if amount <= 0:
                raise BudgetError("O teto tem que ser maior que zero (deixe vazio para tirar).")
        self._budget.set(name, amount)
        return name, amount

    def summary(self, card: str | None = None, month: str | None = None) -> SummaryOut:
        loaded = self._repository.load()
        rules = self._store.load()
        groups = self._tax.options(SAIDA)
        found = sorted({s.card for s in loaded.statements})
        card = card if card in found else None
        all_cards = []
        for c in found:
            last = max((s for s in loaded.statements if s.card == c), key=lambda s: s.due)
            all_cards.append(CardOut(id=c, bank=last.bank, last4=last.card_last4))
        statements = [s for s in loaded.statements if card is None or s.card == card]
        spends = categorize(statements, rules, self._tax)
        budget = self._budget.load() if self._budget else Budget()
        v = build(statements, spends, budget, month, lambda c: self._tax.group(c, SAIDA))
        names = display_names(spends)
        return SummaryOut(
            today=self._today,
            month=v.month,
            months=v.months,
            card=card,
            all_cards=all_cards,
            cards=[
                CardMonthOut(
                    card=c.card,
                    bank=c.bank,
                    closed=c.closed,
                    due=c.due,
                    to_pay=to_float(c.to_pay),
                    personal=to_float(c.personal),
                    business=to_float(c.business),
                )
                for c in v.cards
            ],
            open=v.open,
            personal=to_float(v.personal),
            business=to_float(v.business),
            to_pay=to_float(v.to_pay),
            committed_personal=to_float(v.committed_personal),
            budget_total=to_float(budget.total),
            room=to_float(v.room),
            categories=[_line(x) for x in v.categories],
            business_lines=[_line(x) for x in v.business_lines],
            cuts=[CutOut(tone=c.tone, title=c.title, detail=c.detail, category=c.category) for c in v.cuts],
            commitments=[
                CommitmentOut(
                    competence=c.competence,
                    installments=to_float(c.installments),
                    subscriptions=to_float(c.subscriptions),
                    personal=to_float(c.personal),
                    ending=[EndingOut(name=e.name, amount=to_float(e.amount)) for e in c.ending],
                )
                for c in v.commitments
            ],
            subscriptions=[
                SubscriptionOut(merchant=s.merchant, name=s.name, monthly=to_float(s.monthly), category=s.category)
                for s in v.subscriptions
            ],
            transactions=_transactions(v, names),
            uncategorized=_uncategorized(spends, names),
            category_groups=[CategoryGroupOut(group=g, categories=n) for g, n in groups],
            problems=loaded.problems,
        )


def _line(x) -> CategoryLineOut:
    return CategoryLineOut(
        category=x.category, group=x.group, value=to_float(x.value), budget=to_float(x.budget), count=x.count
    )


def _transactions(v: Management, names: dict[str, str]) -> list[TransactionOut]:
    return [
        TransactionOut(
            day=sp.txn.day,
            card=sp.card,
            name=names.get(sp.txn.merchant, sp.txn.description) if sp.txn.kind != "iof" else sp.txn.description,
            merchant=sp.txn.merchant,
            amount=to_float(sp.txn.amount),
            category=sp.category,
            group=sp.group,
            source=sp.source,
            installment=f"{sp.txn.installment[0]}/{sp.txn.installment[1]}" if sp.txn.installment else None,
            business=sp.group == "Negócios",
        )
        for sp in sorted(v.spends, key=lambda sp: (sp.txn.day, sp.txn.amount), reverse=True)
    ]
