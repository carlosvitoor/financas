"""Análises das faturas: categorias, histórico, assinaturas, parcelas futuras e insights.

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
from financas.modules.cartoes.categories import UNCATEGORIZED
from financas.modules.cartoes.models import Statement, Transaction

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
class Invoice:
    card: str
    competence: str
    due: date
    spent: Decimal  # soma dos lançamentos (gasto da fatura)
    to_pay: Decimal  # total desta fatura (o boleto)
    by_category: dict[str, Decimal]
    count: int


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


@dataclass(frozen=True)
class Insight:
    tone: str  # "warn" | "info" | "ok"
    title: str
    detail: str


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


# -- histórico ----------------------------------------------------------------------------


def invoices(statements: Sequence[Statement], spends: Sequence[Spend]) -> list[Invoice]:
    by_key: dict[tuple[str, str], dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: D(0)))
    for sp in spends:
        by_key[(sp.card, sp.competence)][sp.category] += sp.txn.amount
    result = [
        Invoice(
            s.card, s.competence, s.due, s.spent, s.total, dict(by_key[(s.card, s.competence)]), len(s.transactions)
        )
        for s in statements
    ]
    return sorted(result, key=lambda i: (i.due, i.card))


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
            if t.installment and t.installment[0] < t.installment[1]
        ),
        key=lambda i: i.remaining_total,
        reverse=True,
    )


def add_months(competence: str, n: int) -> str:
    year, month = (int(x) for x in competence.split("-"))
    index = year * 12 + month - 1 + n
    return f"{index // 12}-{index % 12 + 1:02d}"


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
            offset = i + _gap(last_by_card[p.card], start)
            if 1 <= offset <= p.remaining:
                parcel_total += p.amount
        rows.append({"competence": competence, "installments": parcel_total, "subscriptions": monthly_subs})
    return rows


def _gap(a: str, b: str) -> int:
    ya, ma = (int(x) for x in a.split("-"))
    yb, mb = (int(x) for x in b.split("-"))
    return (yb * 12 + mb) - (ya * 12 + ma)


# -- insights -----------------------------------------------------------------------------


def _br(value: Decimal) -> str:
    return "R$ " + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(value: Decimal) -> str:
    return f"{value * 100:.0f}%".replace(".", ",")


def insights(
    statement: Statement,
    current: Sequence[Spend],
    previous: Sequence[Invoice],
    subs: Sequence[Subscription],
    parcels: Sequence[Installment],
    names: dict[str, str],
) -> list[Insight]:
    """Leituras da última fatura, das mais importantes para as menos."""
    out: list[Insight] = []
    spent = statement.spent
    purchases = [sp for sp in current if sp.txn.kind == "compra"]

    if previous:
        avg = sum((i.spent for i in previous), D(0)) / len(previous)
        if avg > 0:
            change = (spent - avg) / avg
            if change > D("0.2"):
                out.append(
                    Insight(
                        "warn",
                        f"Fatura {_pct(change)} acima da sua média",
                        f"{_br(spent)} nesta fatura contra {_br(avg)} em média nas {len(previous)} anteriores.",
                    )
                )
            elif change < D("-0.1"):
                out.append(
                    Insight(
                        "ok",
                        f"Fatura {_pct(-change)} abaixo da sua média",
                        f"{_br(spent)} contra {_br(avg)} em média nas {len(previous)} anteriores.",
                    )
                )

        by_cat: dict[str, Decimal] = defaultdict(lambda: D(0))
        for sp in current:
            by_cat[sp.category] += sp.txn.amount
        increases = []
        for category, value in by_cat.items():
            if category == UNCATEGORIZED:
                continue
            base = sum((i.by_category.get(category, D(0)) for i in previous), D(0)) / len(previous)
            delta = value - base
            if delta > max(D(100), base * D("0.3")):
                increases.append((delta, category, value, base))
        for delta, category, value, base in sorted(increases, reverse=True)[:2]:
            detail = f"{_br(value)} nesta fatura, {_br(delta)} a mais que a média ({_br(base)})."
            out.append(Insight("warn", f"{category} subiu bastante", detail))

    if spent > 0:
        by_cat_now: dict[str, Decimal] = defaultdict(lambda: D(0))
        for sp in current:
            if sp.category != UNCATEGORIZED:
                by_cat_now[sp.category] += sp.txn.amount
        if by_cat_now:
            top_cat, top_value = max(by_cat_now.items(), key=lambda kv: kv[1])
            out.append(
                Insight(
                    "info",
                    f"{top_cat} é onde mais vai dinheiro",
                    f"{_br(top_value)}, {_pct(top_value / spent)} da fatura.",
                )
            )

    by_merchant: dict[str, list[Decimal]] = defaultdict(list)
    for sp in purchases:
        by_merchant[sp.txn.merchant].append(sp.txn.amount)
    frequent = sorted(((sum(v, D(0)), len(v), k) for k, v in by_merchant.items() if len(v) >= 6), reverse=True)
    for total, count, merchant in frequent[:2]:
        out.append(
            Insight(
                "info",
                f"{count} compras em {names.get(merchant, merchant)}",
                f"Somam {_br(total)} (média de {_br(total / count)} por compra).",
            )
        )

    small = [sp.txn.amount for sp in purchases if sp.txn.amount < 30]
    if len(small) >= 15:
        total_small = sum(small, D(0))
        out.append(
            Insight(
                "info",
                f"{len(small)} gastos pequenos somam {_br(total_small)}",
                f"Compras abaixo de R$ 30 são {_pct(total_small / spent)} da fatura. Um por um parecem pouco.",
            )
        )

    iof = sum((sp.txn.amount for sp in current if sp.txn.kind == "iof"), D(0))
    international = sum((sp.txn.amount for sp in current if sp.txn.international), D(0))
    if iof > 0:
        out.append(
            Insight(
                "warn",
                f"{_br(iof)} só de IOF",
                f"Em {_br(international)} de compras internacionais. Pagar em reais (ou com cartão sem IOF) evita esse custo.",
            )
        )

    if purchases:
        biggest = max(purchases, key=lambda sp: sp.txn.amount)
        if biggest.txn.amount >= spent * D("0.1"):
            out.append(
                Insight(
                    "info",
                    f"Maior compra: {names.get(biggest.txn.merchant, biggest.txn.description)}",
                    f"{_br(biggest.txn.amount)} em {biggest.txn.day:%d/%m}, {_pct(biggest.txn.amount / spent)} da fatura.",
                )
            )

    new_parcels = [p for p in parcels if p.current == 1]
    if new_parcels:
        committed = sum((p.remaining_total for p in new_parcels), D(0))
        out.append(
            Insight(
                "info",
                f"{len(new_parcels)} compra(s) parcelada(s) nova(s)",
                f"Comprometem mais {_br(committed)} nas próximas faturas.",
            )
        )

    if statement.limit_total and statement.limit_available is not None:
        used = (statement.limit_total - statement.limit_available) / statement.limit_total
        if used >= D("0.7"):
            out.append(
                Insight(
                    "warn",
                    f"{_pct(used)} do limite usado",
                    f"Disponível: {_br(statement.limit_available)} de {_br(statement.limit_total)}.",
                )
            )

    if subs:
        monthly = sum((s.monthly for s in subs), D(0))
        out.append(
            Insight(
                "info",
                f"{len(subs)} assinatura(s): {_br(monthly)} por mês",
                "Cobranças que se repetem todo mês. Veja a lista em Compromissos.",
            )
        )

    pending = sum((sp.txn.amount for sp in current if sp.category == UNCATEGORIZED), D(0))
    if spent > 0 and pending / spent >= D("0.05"):
        out.append(
            Insight(
                "info",
                f"{_br(pending)} sem categoria",
                f"{_pct(pending / spent)} da fatura. Categorize na aba Categorizar para os insights ficarem mais precisos.",
            )
        )
    return out
