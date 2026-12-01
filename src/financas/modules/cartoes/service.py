"""Caso de uso: faturas + categorias suas -> painel do cartão."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from financas.core.categorias import SAIDA, Taxonomy
from financas.modules.cartoes.analysis import (
    Spend,
    add_months,
    categorize,
    commitments,
    display_names,
    insights,
    installments,
    invoices,
    subscriptions,
)
from financas.modules.cartoes.categories import UNCATEGORIZED, CategoryStore
from financas.modules.cartoes.models import Statement
from financas.modules.cartoes.repository import StatementRepository
from financas.modules.cartoes.schemas import (
    CardOut,
    CategoryGroupOut,
    CategoryRowOut,
    CommitmentOut,
    InsightOut,
    InstallmentOut,
    InvoiceOut,
    MerchantRowOut,
    SubscriptionOut,
    SummaryOut,
    TransactionOut,
)

D = Decimal
HISTORY_WINDOW = 6  # faturas anteriores usadas na média e na detecção de assinaturas


def _f(value: Decimal | None) -> float | None:
    return float(round(value, 2)) if value is not None else None


def _invoice(statement: Statement, by_category: dict[str, Decimal]) -> InvoiceOut:
    return InvoiceOut(
        competence=statement.competence,
        due=statement.due,
        closing=statement.closing,
        spent=_f(statement.spent),
        to_pay=_f(statement.total),
        count=len(statement.transactions),
        by_category={k: _f(v) for k, v in by_category.items()},
    )


def _merchant_rows(spends: list[Spend], names: dict[str, str]) -> list[MerchantRowOut]:
    groups: dict[str, list[Spend]] = defaultdict(list)
    for sp in spends:
        if sp.txn.kind != "iof":
            groups[sp.txn.merchant].append(sp)
    rows = []
    for merchant, items in groups.items():
        latest = max(items, key=lambda sp: sp.txn.day)
        rows.append(
            MerchantRowOut(
                merchant=merchant,
                name=names.get(merchant, merchant),
                category=latest.category,
                source=latest.source,
                count=len(items),
                total=_f(sum((sp.txn.amount for sp in items), D(0))),
                last_day=latest.txn.day,
            )
        )
    return sorted(rows, key=lambda r: r.total, reverse=True)


class CartoesService:
    def __init__(
        self, repository: StatementRepository, store: CategoryStore, today: date, tax: Taxonomy | None = None
    ) -> None:
        self._tax = tax or Taxonomy.load()
        self._repository = repository
        self._store = store
        self._today = today

    def set_category(self, merchant: str, category: str | None) -> str:
        name = " ".join((category or "").split())
        self._store.save(merchant, name or None)
        return name or ""

    def add_statement(self, content: bytes):
        return self._repository.add(content)

    def summary(self, card: str | None = None) -> SummaryOut:
        loaded = self._repository.load()
        rules = self._store.load()
        groups = self._tax.options(SAIDA)
        options = [c for _, names in groups for c in names]
        group_out = [CategoryGroupOut(group=g, categories=names) for g, names in groups]
        cards_found = sorted({s.card for s in loaded.statements})
        card = card if card in cards_found else (cards_found[0] if cards_found else None)

        cards = []
        for c in cards_found:
            last = max((s for s in loaded.statements if s.card == c), key=lambda s: s.due)
            cards.append(
                CardOut(
                    id=c,
                    bank=last.bank,
                    last4=last.card_last4,
                    limit_total=_f(last.limit_total),
                    limit_available=_f(last.limit_available),
                    invoices=sum(1 for s in loaded.statements if s.card == c),
                )
            )

        empty = SummaryOut(
            today=self._today,
            cards=cards,
            card=card,
            invoice=None,
            previous_average=None,
            insights=[],
            categories=[],
            top_merchants=[],
            transactions=[],
            history=[],
            subscriptions=[],
            installments=[],
            commitments=[],
            uncategorized=[],
            merchants=[],
            category_options=options,
            category_groups=group_out,
            problems=loaded.problems,
        )
        statements = [s for s in loaded.statements if s.card == card]
        if not statements:
            return empty

        spends = categorize(statements, rules, self._tax)
        names = display_names(spends)
        history = invoices(statements, spends)
        last = statements[-1]
        current = [sp for sp in spends if sp.competence == last.competence]
        previous = [i for i in history if i.due < last.due][-HISTORY_WINDOW:]
        window = [i.competence for i in history][-(HISTORY_WINDOW + 1) :]
        subs = subscriptions(spends, window)
        parcels = installments(last, names)
        commits = commitments({card: last.competence}, parcels, subs)
        last_categories = next(i.by_category for i in history if i.competence == last.competence)

        categories = []
        for category, value in sorted(last_categories.items(), key=lambda kv: kv[1], reverse=True):
            average = (
                sum((i.by_category.get(category, D(0)) for i in previous), D(0)) / len(previous) if previous else None
            )
            categories.append(
                CategoryRowOut(
                    category=category,
                    value=_f(value),
                    average=_f(average),
                    delta=_f(value - average) if average is not None else None,
                )
            )

        merchants = _merchant_rows(spends, names)
        by_statement = {s.competence: s for s in statements}
        return SummaryOut(
            today=self._today,
            cards=cards,
            card=card,
            invoice=_invoice(last, last_categories),
            previous_average=_f(sum((i.spent for i in previous), D(0)) / len(previous)) if previous else None,
            insights=[
                InsightOut(tone=i.tone, title=i.title, detail=i.detail)
                for i in insights(last, current, previous, subs, parcels, names)
            ],
            categories=categories,
            top_merchants=_merchant_rows(current, names)[:10],
            transactions=[
                TransactionOut(
                    day=sp.txn.day,
                    description=sp.txn.description,
                    name=names.get(sp.txn.merchant, sp.txn.description),
                    merchant=sp.txn.merchant,
                    amount=_f(sp.txn.amount),
                    category=sp.category,
                    source=sp.source,
                    installment=f"{sp.txn.installment[0]}/{sp.txn.installment[1]}" if sp.txn.installment else None,
                    international=sp.txn.international,
                    kind=sp.txn.kind,
                )
                for sp in sorted(current, key=lambda sp: sp.txn.day, reverse=True)
            ],
            history=[_invoice(by_statement[i.competence], i.by_category) for i in history],
            subscriptions=[
                SubscriptionOut(
                    merchant=s.merchant,
                    name=s.name,
                    monthly=_f(s.monthly),
                    months=s.months,
                    last_day=s.last_day,
                    category=s.category,
                )
                for s in subs
            ],
            installments=[
                InstallmentOut(
                    name=p.name,
                    day=p.day,
                    current=p.current,
                    total=p.total,
                    amount=_f(p.amount),
                    remaining=p.remaining,
                    remaining_total=_f(p.remaining_total),
                    ends=add_months(last.competence, p.remaining),
                )
                for p in parcels
            ],
            commitments=[
                CommitmentOut(
                    competence=c["competence"], installments=_f(c["installments"]), subscriptions=_f(c["subscriptions"])
                )
                for c in commits
            ],
            uncategorized=[m for m in merchants if m.category == UNCATEGORIZED],
            merchants=merchants,
            category_options=options,
            category_groups=group_out,
            problems=loaded.problems,
        )
