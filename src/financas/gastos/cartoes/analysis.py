"""Análises das faturas: categorias, assinaturas e parcelas futuras.

Tudo aqui é função pura sobre faturas já lidas.
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from financas.core.categorias import SAIDA, Taxonomy
from financas.core.months import gap
from financas.core.months import shift as add_months
from financas.gastos.cartoes.categories import UNCATEGORIZED
from financas.gastos.cartoes.models import Statement, Transaction

D = Decimal
# Serviços de assinatura conhecidos: basta aparecer em 2 faturas para contar.
KNOWN_SUBSCRIPTIONS = (
    "SPOTIFY",
    "NETFLIX",
    "CRUNCHY",
    "GOOGLEONE",
    "APPLECOM",
    "AMAZONPRIM",
    "PRIMEVIDEO",
    "YOUTUBE",
    "DISNEY",
    "HBO",
    "MAXCOM",
    "DEEZER",
    "PARAMOUNT",
    "GLOBOPLAY",
    "OPENAI",
    "CHATGPT",
    "MICROSOFT",
    "XBOX",
    "PLAYSTATIO",
    "NINTENDO",
    "GYM",
    "ACADEMIA",
    "SMARTFIT",
    "WELLHUB",
    "GYMPASS",
    "ICLOUD",
)
# Gastos de hábito (mesmo lugar todo mês) que não são assinatura, a menos que seja um serviço conhecido.
HABIT_GROUPS = ("Alimentação", "Locomoção")


@dataclass(frozen=True)
class Spend:
    txn: Transaction
    card: str
    competence: str  # mês da fatura (vencimento), "AAAA-MM"
    category: str
    source: str  # "você" | "banco" | "automática" | "—"
    group: str = ""  # grupo da categoria (core/categorias.py)


@dataclass(frozen=True)
class Subscription:
    merchant: str
    name: str
    monthly: Decimal  # valor da última cobrança
    months: int  # em quantas faturas apareceu
    last_day: date
    category: str


@dataclass(frozen=True)
class Installment:
    card: str
    merchant: str
    name: str
    day: date  # data da compra
    current: int
    total: int
    amount: Decimal  # valor da parcela

    @property
    def remaining(self) -> int:
        return self.total - self.current

    @property
    def remaining_total(self) -> Decimal:
        return self.amount * self.remaining


# -- categorias ---------------------------------------------------------------------------


def canonical_merchants(statements: Sequence[Statement]) -> dict[str, str]:
    """Junta chaves em que uma é o começo da outra ("GOOGLEONE" e "GOOGLEONES", cidade colada)."""
    keys = sorted({t.merchant for s in statements for t in s.transactions}, key=len)
    canonical: dict[str, str] = {}
    for key in keys:
        base = next((k for k in canonical.values() if len(k) >= 8 and key.startswith(k)), None)
        canonical[key] = base or key
    return canonical


def categorize(statements: Sequence[Statement], rules: dict[str, str], tax: Taxonomy | None = None) -> list[Spend]:
    """Categoria de cada compra: sua regra > palavras/padrões das categorias > categoria do banco > assinatura conhecida.

    O IOF de compra internacional segue a compra que o gerou: é dividido entre as categorias das compras
    internacionais da mesma fatura, na proporção do valor (ex.: IOF da N2G vai para "Estoque Mercado Livre").
    """
    tax = tax or Taxonomy.load()
    canonical = canonical_merchants(statements)
    spends = []
    for s in statements:
        own: list[Spend] = []
        iofs = []
        for t in s.transactions:
            if canonical.get(t.merchant, t.merchant) != t.merchant:
                t = replace(t, merchant=canonical[t.merchant])
            if t.kind == "iof":
                iofs.append(t)
                continue
            if t.merchant in rules:
                category, source = tax.resolve(rules[t.merchant], SAIDA), "você"
            elif known := tax.match(t.description, SAIDA):
                category, source = known, "automática"
            elif tax.from_bank(t.bank_category):
                category, source = tax.from_bank(t.bank_category), "banco"
            elif any(k in t.merchant for k in KNOWN_SUBSCRIPTIONS):
                category, source = "Outras assinaturas", "automática"  # o banco chama de "outros"
            else:
                category, source = UNCATEGORIZED, "—"
            own.append(Spend(t, s.card, s.competence, category, source, tax.group(category, SAIDA)))
        spends += own + _split_iof(iofs, own, s, rules, tax)
    return spends


def _split_iof(
    iofs: list[Transaction], spends: list[Spend], s: Statement, rules: dict[str, str], tax: Taxonomy
) -> list[Spend]:
    """Reparte cada IOF entre as categorias das compras internacionais da fatura (sem compra: fica em IOF e taxas)."""
    out: list[Spend] = []
    weights: dict[str, Decimal] = defaultdict(Decimal)
    for sp in spends:
        if sp.txn.international and sp.txn.amount > 0:
            weights[sp.category] += sp.txn.amount
    total = sum(weights.values(), D(0))
    for t in iofs:
        if t.merchant in rules:  # regra sua para o IOF vence
            category = tax.resolve(rules[t.merchant], SAIDA)
            out.append(Spend(t, s.card, s.competence, category, "você", tax.group(category, SAIDA)))
            continue
        if not total:
            out.append(Spend(t, s.card, s.competence, "IOF e taxas", "banco", tax.group("IOF e taxas", SAIDA)))
            continue
        left = t.amount
        items = sorted(weights.items(), key=lambda kv: -kv[1])
        for i, (category, weight) in enumerate(items):
            part = left if i == len(items) - 1 else (t.amount * weight / total).quantize(D("0.01"))
            left -= part
            piece = replace(t, amount=part, description=f"IOF ({category})")
            out.append(Spend(piece, s.card, s.competence, category, "automática", tax.group(category, SAIDA)))
    return out


def display_names(spends: Sequence[Spend]) -> dict[str, str]:
    """Nome para exibir por estabelecimento: a grafia mais legível (com mais espaços) que apareceu."""
    best: dict[str, str] = {}
    for sp in spends:
        name = sp.txn.description
        current = best.get(sp.txn.merchant)
        if current is None or name.count(" ") > current.count(" "):
            best[sp.txn.merchant] = name
    return {k: _tidy(v) for k, v in best.items()}


def _tidy(name: str) -> str:
    """Tira a cidade colada no fim ("BestMarketSAO PAULOBRA" -> "BestMarket")."""
    cleaned = re.sub(r"(SAO|Sao)\s?(PAULO|Paulo|PAUL|PAU|PA|P)?\s?(BRA|BR|B)?$", "", name).strip(" *-")
    return cleaned or name


# -- assinaturas --------------------------------------------------------------------------


def subscriptions(spends: Sequence[Spend], window: Sequence[str]) -> list[Subscription]:
    """Cobranças que se repetem: mesmo estabelecimento, valor parecido, em várias faturas.

    `window` são as competências consideradas (as últimas faturas). Conta se aparecer em 3+
    faturas com valor estável, ou em 2+ se for um serviço de assinatura conhecido.
    """
    names = display_names(spends)
    groups: dict[str, list[Spend]] = defaultdict(list)
    for sp in spends:
        if sp.competence in window and sp.txn.kind == "compra" and not sp.txn.installment:
            groups[sp.txn.merchant].append(sp)
    found = []
    for merchant, items in groups.items():
        months = {sp.competence for sp in items}
        per_month = defaultdict(list)
        for sp in items:
            per_month[sp.competence].append(sp.txn.amount)
        if any(len(v) > 2 for v in per_month.values()):
            continue  # compra frequente (mercado, Uber), não assinatura
        values = [sp.txn.amount for sp in items]
        median = D(statistics.median(values))
        stable = all(abs(v - median) <= median * D("0.25") for v in values)
        known = any(k in merchant for k in KNOWN_SUBSCRIPTIONS)
        habit = items[-1].group in HABIT_GROUPS
        if stable and ((len(months) >= 3 and not habit) or (known and len(months) >= 2)):
            last = max(items, key=lambda sp: sp.txn.day)
            found.append(
                Subscription(merchant, names[merchant], last.txn.amount, len(months), last.txn.day, last.category)
            )
    return sorted(found, key=lambda s: s.monthly, reverse=True)


# -- parcelas e compromissos --------------------------------------------------------------


def installments(statement: Statement, names: dict[str, str]) -> list[Installment]:
    """Compras parceladas da fatura que ainda têm parcelas pela frente."""
    return sorted(
        (
            Installment(
                statement.card,
                t.merchant,
                names.get(t.merchant, t.description),
                t.day,
                t.installment[0],
                t.installment[1],
                t.amount,
            )
            for t in statement.transactions
            if t.installment and t.installment[0] < t.installment[1] and not t.prepaid
        ),
        key=lambda i: i.remaining_total,
        reverse=True,
    )


def commitments(
    last_by_card: dict[str, str], parcels: Sequence[Installment], subs: Sequence[Subscription], months: int = 6
) -> list[dict]:
    """Próximas faturas: parcelas já contratadas + assinaturas esperadas, mês a mês."""
    start = max(last_by_card.values()) if last_by_card else None
    if start is None:
        return []
    rows = []
    monthly_subs = sum((s.monthly for s in subs), D(0))
    for i in range(1, months + 1):
        competence = add_months(start, i)
        parcel_total = D(0)
        for p in parcels:
            # meses depois da última fatura daquele cartão (um cartão pode estar com fatura mais antiga)
            offset = i + gap(last_by_card[p.card], start)
            if 1 <= offset <= p.remaining:
                parcel_total += p.amount
        rows.append({"competence": competence, "installments": parcel_total, "subscriptions": monthly_subs})
    return rows
