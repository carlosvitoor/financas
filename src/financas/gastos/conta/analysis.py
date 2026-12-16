"""Visão da conta: lançamentos classificados, meses cobertos e previsão das saídas recorrentes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from financas.core.categorias import Taxonomy
from financas.gastos.conta.classify import Bill, CardIssuer, Movement, Recurring, classify, recurring
from financas.gastos.conta.repository import Loaded

PROJECT_IF_WITHIN = 62  # dias: só prevê o resto do ano se o último extrato for recente


@dataclass
class Account:
    moves: list[Movement]
    months: list[str]  # meses inteiros cobertos por extratos, em ordem
    last_day: date | None  # último dia coberto
    recurring: list[Recurring]

    def future_months(self, year: int, today: date) -> list[str]:
        """Meses do ano depois do último extrato (onde entram as saídas recorrentes previstas)."""
        if not self.last_day or (today - self.last_day).days > PROJECT_IF_WITHIN:
            return []
        # o mês do último extrato já tem dados reais (mesmo que parcial): a previsão começa no seguinte
        first = (self.last_day.year + (self.last_day.month == 12), self.last_day.month % 12 + 1)
        return [f"{year}-{m:02d}" for m in range(1, 13) if (year, m) >= first]


def analyze(
    loaded: Loaded,
    rules: dict[str, dict[str, str]],
    cards: tuple[CardIssuer, ...] = (),
    bills: tuple[Bill, ...] = (),
    tax: Taxonomy | None = None,
) -> Account:
    """`cards`: cartões com aba própria em Cartões; `bills`: as faturas deles (o pagamento não conta aqui)."""
    moves = classify(loaded.entries, rules, loaded.holder, cards, bills, tax)
    months: list[str] = []
    for s in loaded.statements:
        if s.full_month and s.label not in months:
            months.append(s.label)
    months.sort()
    last_day = max((s.end for s in loaded.statements), default=None)
    return Account(moves, months, last_day, recurring(moves, months))


def card_folders(cartoes_root) -> tuple[CardIssuer, ...]:
    """Cartões que têm faturas em data/cartoes, descritos pelo leitor de fatura do banco (pasta = leitor)."""
    import re

    from financas.gastos.cartoes.api import READERS

    if not cartoes_root.is_dir():
        return ()
    out = []
    for folder in sorted(p for p in cartoes_root.iterdir() if p.is_dir() and any(p.glob("*.pdf"))):
        reader = READERS.get(folder.name)
        meta = reader.meta if reader else {}
        bank = meta.get("bank", folder.name.capitalize())
        name = meta.get("name_in_account", re.escape(folder.name.upper()))
        out.append(CardIssuer(folder.name, bank, meta.get("payment_in_account", name), name))
    return tuple(out)


def card_bills(cartoes_root, cache) -> tuple[Bill, ...]:
    """Faturas lidas na aba Cartões: (cartão, vencimento, total)."""
    from financas.gastos.cartoes.api import StatementRepository

    return tuple((s.card, s.due, s.total) for s in StatementRepository(cartoes_root, cache).load().statements)


def load_account(ctx) -> tuple[Loaded, Account | None]:
    """Extratos + suas regras + cartões + categorias: a conta classificada, como todas as telas usam."""
    from financas.gastos.conta.repository import AccountRepository
    from financas.gastos.conta.store import RuleStore

    root = ctx.settings.sources.conta
    loaded = AccountRepository(root, ctx.file_cache("conta"), ctx.settings.start).load()
    if not loaded.statements:
        return loaded, None
    cartoes = ctx.settings.sources.cartoes
    account = analyze(
        loaded,
        RuleStore(root / "regras.json").load(),
        card_folders(cartoes),
        card_bills(cartoes, ctx.file_cache("cartoes")),
        ctx.taxonomy(),
    )
    return loaded, account
