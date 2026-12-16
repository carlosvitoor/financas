"""Gastos do mês (cálculo puro): cada saída lida, somada por mês, grupo e categoria.

Entra tudo o que é consumo seu, pago no cartão ou na conta, pela data da compra. Não entram: negócios (estoque,
fornecedores), pagamento de fatura, cofrinho e parcelas (a compra parcelada aparece em Fixas e assinaturas).
Um mês é "lido até" o último dia que todas as fontes já cobrem.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from financas.core import months

ZERO = Decimal(0)


@dataclass(frozen=True)
class Out:
    day: date
    group: str
    category: str
    amount: Decimal


@dataclass(frozen=True)
class Category:
    name: str
    total: Decimal
    count: int


@dataclass(frozen=True)
class Group:
    name: str
    total: Decimal
    count: int
    previous: Decimal | None  # no mês anterior (None: mês anterior não foi lido inteiro)
    categories: tuple[Category, ...]


@dataclass(frozen=True)
class Month:
    competence: str
    total: Decimal
    previous: Decimal | None
    read_until: date  # último dia lido neste mês
    complete: bool  # o mês inteiro foi lido
    groups: tuple[Group, ...]


def _month_end(c: str) -> date:
    return months.month_start(date(int(c[:4]), int(c[5:]), 1), 1) - timedelta(days=1)


def build_months(outs: Sequence[Out], since: date, until: date) -> list[Month]:
    """`until`: último dia lido em todas as fontes (o que vem depois ainda não chegou)."""
    rows = [o for o in outs if since <= o.day <= until]
    by: dict[str, list[Out]] = defaultdict(list)
    for o in rows:
        by[f"{o.day:%Y-%m}"].append(o)
    competences = sorted(by)
    out: list[Month] = []
    totals: dict[str, dict[str, Decimal]] = {}
    for c in competences:
        groups: dict[str, list[Out]] = defaultdict(list)
        for o in by[c]:
            groups[o.group].append(o)
        totals[c] = {g: sum((o.amount for o in items), ZERO) for g, items in groups.items()}
    for i, c in enumerate(competences):
        end = _month_end(c)
        first = date(int(c[:4]), int(c[5:]), 1)
        complete = since <= first and until >= end
        prev = competences[i - 1] if i else None
        prev_ok = prev is not None and out[i - 1].complete
        groups = []
        for g, total in sorted(totals[c].items(), key=lambda kv: -kv[1]):
            items = [o for o in by[c] if o.group == g]
            cats: dict[str, list[Out]] = defaultdict(list)
            for o in items:
                cats[o.category].append(o)
            groups.append(
                Group(
                    g,
                    total,
                    len(items),
                    totals[prev].get(g, ZERO) if prev_ok else None,
                    tuple(
                        sorted(
                            (Category(k, sum((o.amount for o in v), ZERO), len(v)) for k, v in cats.items()),
                            key=lambda x: -x.total,
                        )
                    ),
                )
            )
        out.append(
            Month(
                c,
                sum(totals[c].values(), ZERO),
                sum(totals[prev].values(), ZERO) if prev_ok else None,
                min(end, until),
                complete,
                tuple(groups),
            )
        )
    return out
