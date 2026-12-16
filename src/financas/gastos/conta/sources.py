"""De onde vêm os dados da Conta (o conector): o único lugar que sabe onde estão os extratos.

Trocar a origem dos extratos = trocar a classe em `account_source`. O resto do sistema só chama `load_account`.
"""

from __future__ import annotations

import re
from pathlib import Path

from financas.gastos.cartoes.api import READERS as CARD_READERS
from financas.gastos.cartoes.api import card_source, load_cards
from financas.gastos.conta.analysis import Account, analyze
from financas.gastos.conta.classify import CardIssuer
from financas.gastos.conta.ports import AccountSource
from financas.gastos.conta.repository import AccountRepository, Loaded
from financas.gastos.conta.store import RuleStore


def account_source(ctx, *, full: bool = False) -> AccountSource:
    """`full`: sem o corte do começo dos dados (para histórico de valores, nunca para saldos e totais)."""
    return AccountRepository(ctx.folder("conta"), ctx.file_cache("conta"), None if full else ctx.settings.start)


def rules(ctx) -> RuleStore:
    """Suas regras de categoria por contraparte (data/conta/regras.json)."""
    return RuleStore(_file(ctx, "regras"))


def _file(ctx, name: str) -> Path:
    return ctx.folder("conta") / f"{name}.json"


def load_account(ctx, *, full: bool = False) -> tuple[Loaded, Account | None]:
    """Extratos + suas regras + cartões + categorias: a conta classificada, a mesma para todas as telas."""
    return ctx.memo(f"conta:{full}", lambda: _load(ctx, full))


def _load(ctx, full: bool) -> tuple[Loaded, Account | None]:
    loaded = account_source(ctx, full=full).load()
    if not loaded.statements:
        return loaded, None
    bills = tuple((s.card, s.due, s.total) for s in load_cards(ctx).statements)
    return loaded, analyze(loaded, rules(ctx).load(), _issuers(ctx), bills, ctx.taxonomy())


def _issuers(ctx) -> tuple[CardIssuer, ...]:
    """Cartões com fatura, descritos pelo leitor de fatura do banco (como o pagamento aparece na conta)."""
    out = []
    for card in card_source(ctx).cards():
        reader = CARD_READERS.get(card)
        meta = reader.meta if reader else {}
        name = meta.get("name_in_account", re.escape(card.upper()))
        out.append(CardIssuer(card, meta.get("bank", card.capitalize()), meta.get("payment_in_account", name), name))
    return tuple(out)
