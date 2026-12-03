"""Despesas fixas: o que sai todo mês, organizado por despesa (Aluguel, Condomínio, Luz, Terapia...).

Uma despesa fixa junta um ou mais "pagadores" da conta ou dos cartões. Quando você troca de
administradora (de uma imobiliária para outra) ou o banco escreve o nome de dois jeitos
("CLARO" e "DA CLARO CELULAR"), é a mesma despesa. De onde vem cada uma:
1. sua escolha (você juntou um pagador a uma despesa, ou deu outro nome) — data/processado/fixas.json;
2. catálogo de despesas fixas comuns (aluguel, condomínio, luz, celular, terapia, streaming...);
3. o que se repete sozinho: na conta, em 3 dos últimos 4 meses; nos cartões, cobranças recorrentes.
Só entra o que apareceu recentemente (o que parou de cobrar sai sozinho).
Parcelas ficam à parte: são fixas até acabar.
"""

from __future__ import annotations

import json
import os
import re
import statistics
import threading
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.gastos.cartoes.api import (
    CategoryStore,
    StatementRepository,
    add_months,
    categorize,
    display_names,
    installments,
    subscriptions,
)
from financas.gastos.conta.api import SAIDA, Tag, load_account

D = Decimal
CARD_WINDOW = 7  # faturas olhadas para achar assinaturas
RECENT_DAYS = 62  # a despesa precisa ter aparecido nesse intervalo antes do último dado
# categorias que são despesa fixa por natureza: classificou como uma delas, entra aqui sozinha
# (Despesa paga por sessão semanal: preferencias.json "sessoes_semanais"; o valor do mês é
# preço x 52/12, não a média dos Pix, que juntam 2 a 5 sessões.)
FIXED_BY_NATURE = {
    "Aluguel",
    "Condomínio",
    "Luz",
    "Água e gás",
    "Internet e telefone",
    "Celular",
    "Terapia",
    "Academia",
    "Consultas e plano",
    "Streaming e música",
    "Nuvem e apps",
    "Outras assinaturas",
}
VALUE_MONTHS = 3  # o valor por mês é a média dos últimos meses com cobrança
HISTORY_MONTHS = 6  # meses mostrados na tabela
_LOCK = threading.Lock()

# (nome da despesa, categoria, padrão no nome do pagador)
CATALOG: tuple[tuple[str, str, str], ...] = (
    ("Aluguel", "Moradia", r"QUINTO ?ANDAR|ALUGUEL|LOCACAO"),
    ("Condomínio", "Moradia", r"CONDOMIN"),
    ("Luz", "Contas da casa", r"ELETROPAULO|\bENEL\b|\bLIGHT\b|CEMIG|COPEL|CELESC|ENERGISA"),
    ("Água", "Contas da casa", r"SABESP|SANEAMENTO|\bAGUA\b"),
    ("Gás", "Contas da casa", r"COMGAS|NATURGY|ULTRAGAZ|LIQUIGAS"),
    ("Celular", "Contas da casa", r"\bCLARO\b|\bTIM\b|\bVIVO\b"),
    ("Internet / telefone", "Contas da casa", r"TELEFONICA|\bNET\b|INTERNET|FIBRA"),
    ("Terapia", "Saúde", r"PSICOLOG|TERAPIA|PSICOTERAP"),
    ("Plano de saúde", "Saúde", r"UNIMED|\bAMIL\b|BRADESCO SAUDE|SULAMERICA SAUDE|HAPVIDA|NOTRE ?DAME"),
    ("Academia", "Saúde", r"\bGYM\b|ACADEMIA|SMART ?FIT|WELLHUB|GYMPASS|TOTALPASS"),
    ("Spotify", "Assinaturas", r"SPOTIFY"),
    ("Crunchyroll", "Assinaturas", r"CRUNCHY"),
    ("Netflix", "Assinaturas", r"NETFLIX"),
    ("YouTube Premium", "Assinaturas", r"YOUTUBE"),
    ("Google One", "Assinaturas", r"GOOGLE ?ONE"),
    ("Apple (iCloud / App Store)", "Assinaturas", r"APPLE ?COM|ICLOUD"),
    ("Amazon Prime", "Assinaturas", r"AMAZON ?PRIME|PRIME ?VIDEO"),
    ("Disney+", "Assinaturas", r"DISNEY"),
    ("Max", "Assinaturas", r"\bHBO\b|\bMAX ?COM"),
    ("Globoplay", "Assinaturas", r"GLOBOPLAY"),
    ("ChatGPT", "Assinaturas", r"OPENAI|CHATGPT"),
    ("Xbox / PlayStation", "Assinaturas", r"XBOX|PLAYSTATION|\bPSN\b"),
)


def _norm(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", plain).split())


def catalog(name: str) -> tuple[str, str] | None:
    text = _norm(name)
    for fixed, category, pattern in CATALOG:
        if re.search(pattern, text):
            return fixed, category
    return None


@dataclass
class Payer:
    """Um pagador (destinatário na conta ou estabelecimento no cartão) e o que pagou por mês."""

    id: str  # "conta:<chave>" ou "<cartão>:<chave>"
    name: str
    origin: str  # "Conta corrente" | "Cartão Itaú"...
    how: str
    category: str
    by_month: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    last_day: date | None = None
    recent: bool = False  # apareceu nos últimos RECENT_DAYS
    recurring: bool = False  # a detecção automática achou que se repete


@dataclass(frozen=True)
class Fixed:
    id: str  # "grupo:<nome>"
    name: str
    category: str
    origins: tuple[str, ...]
    hows: tuple[str, ...]
    payers: tuple[tuple[str, str, str], ...]  # (id, nome, origem) de cada pagador
    monthly: Decimal
    months: int  # meses com cobrança entre os últimos 4
    window: int
    last_day: date
    source: str  # "você" | "catálogo" | "automática"
    hidden: bool = False
    history: tuple[Decimal, ...] = ()  # valor pago em cada mês de FixedReport.months


@dataclass(frozen=True)
class Parcel:
    name: str
    origin: str
    current: int
    total: int
    amount: Decimal
    remaining: int
    remaining_total: Decimal
    ends: str  # competência da última parcela


@dataclass(frozen=True)
class Candidate:
    id: str
    name: str
    origin: str
    category: str
    total: Decimal  # nos últimos meses
    months: int
    last_day: date


@dataclass
class FixedReport:
    today: date
    items: list[Fixed]
    parcels: list[Parcel]
    candidates: list[Candidate]
    names: list[str]  # nomes de despesa conhecidos (para juntar um pagador)
    salary_month: Decimal | None
    problems: list[str]
    months: list[str] = field(default_factory=list)  # os últimos meses mostrados na tabela


class FixedStore:
    """data/processado/fixas.json: {"grupos": {pagador: despesa}, "nao_fixas": [ids]}."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> dict:
        if not self._path.exists():
            return {"grupos": {}, "nao_fixas": []}
        data = json.loads(self._path.read_text(encoding="utf-8"))
        return {"grupos": dict(data.get("grupos", {})), "nao_fixas": list(data.get("nao_fixas", []))}

    def _save(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        body = {"grupos": dict(sorted(data["grupos"].items())), "nao_fixas": sorted(set(data["nao_fixas"]))}
        temp.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self._path)

    def hide(self, item_id: str, hidden: bool) -> None:
        with _LOCK:
            data = self.load()
            ids = set(data["nao_fixas"])
            (ids.add if hidden else ids.discard)(item_id)
            data["nao_fixas"] = list(ids)
            self._save(data)

    def group(self, payer_id: str, name: str | None) -> None:
        with _LOCK:
            data = self.load()
            if name:
                data["grupos"][payer_id] = name
                data["nao_fixas"] = [i for i in data["nao_fixas"] if i not in (payer_id, f"grupo:{name}")]
            else:
                data["grupos"].pop(payer_id, None)
            self._save(data)

    def rename(self, old: str, new: str, payer_ids: list[str]) -> None:
        """Renomeia uma despesa: todos os pagadores dela passam a apontar para o novo nome."""
        with _LOCK:
            data = self.load()
            for pid in payer_ids:
                data["grupos"][pid] = new
            data["nao_fixas"] = [f"grupo:{new}" if i == f"grupo:{old}" else i for i in data["nao_fixas"]]
            self._save(data)


def _how(kind: str) -> str:
    kind = kind.upper()
    if "DÉBITO" in kind or "DEBITO" in kind:
        return "débito automático"
    if "BOLETO" in kind:
        return "boleto"
    if "PIX" in kind:
        return "Pix"
    return "conta"


def _clean(name: str) -> str:
    """ "EBN *SPOTIFYCUR" -> "SPOTIFYCUR"; tira prefixos de intermediador."""
    return re.sub(r"^(EBN|MP|PG|PAG|IFD|DL|HTM|EC)\s*\*\s*", "", name.strip(), flags=re.I).strip() or name


def _payers(ctx, cartoes_root, card_cache) -> tuple[list[Payer], list[Parcel], Decimal | None, list[str]]:
    payers: list[Payer] = []
    parcels: list[Parcel] = []
    problems: list[str] = []
    salary_month = None

    loaded, account = load_account(ctx)
    problems += loaded.problems
    if account is not None:
        last_day = max(s.end for s in loaded.statements)
        recurring = {r.key for r in account.recurring}
        by_key: dict[str, Payer] = {}
        for m in account.moves:
            if m.direction != SAIDA or not m.counted:
                continue
            p = by_key.get(m.key)
            if p is None:
                p = by_key[m.key] = Payer(
                    f"conta:{m.key}",
                    m.name,
                    "Conta corrente",
                    _how(m.entry.kind),
                    m.category,
                    recurring=m.key in recurring,
                )
            p.by_month[m.month] += m.value
            p.last_day = max(p.last_day or m.entry.day, m.entry.day)
            p.category, p.how = m.category, _how(m.entry.kind)
        for p in by_key.values():
            p.recent = (last_day - p.last_day).days <= RECENT_DAYS
        payers += by_key.values()
        salaries: dict[str, Decimal] = defaultdict(Decimal)
        for m in account.moves:
            if m.tag is Tag.SALARY and m.month in account.months:
                salaries[m.month] += m.value
        if salaries:
            salary_month = D(str(statistics.median(salaries.values()))).quantize(D("0.01"))

    cards = StatementRepository(cartoes_root, card_cache, ctx.settings.start).load()
    problems += cards.problems
    rules = CategoryStore(cartoes_root / "categorias.json").load()
    by_card = defaultdict(list)
    for s in cards.statements:
        by_card[s.card].append(s)
    for card, statements in sorted(by_card.items()):
        latest = statements[-1]
        origin = f"Cartão {latest.bank}"
        spends = categorize(statements, rules, ctx.taxonomy())
        names = display_names(spends)
        window = [s.competence for s in statements][-CARD_WINDOW:]
        recent = set(window[-2:])
        subs = {s.merchant for s in subscriptions(spends, window)}
        by_key: dict[str, Payer] = {}
        for sp in spends:
            if sp.txn.kind != "compra" or sp.txn.installment:
                continue
            key = sp.txn.merchant
            p = by_key.get(key)
            if p is None:
                p = by_key[key] = Payer(
                    f"{card}:{key}",
                    _clean(names.get(key, sp.txn.description)),
                    origin,
                    "no cartão",
                    sp.category,
                    recurring=key in subs,
                )
            p.by_month[sp.competence] += sp.txn.amount
            p.last_day = max(p.last_day or sp.txn.day, sp.txn.day)
            p.category = sp.category
            p.recent = p.recent or sp.competence in recent
        payers += by_key.values()
        for i in installments(latest, names):
            parcels.append(
                Parcel(
                    _clean(i.name),
                    origin,
                    i.current,
                    i.total,
                    i.amount,
                    i.remaining,
                    i.remaining_total,
                    add_months(latest.competence, i.remaining),
                )
            )
    return payers, parcels, salary_month, problems


def _last_months(today: date, n: int) -> list[str]:
    index = today.year * 12 + today.month - 1
    return [f"{(index - k) // 12}-{(index - k) % 12 + 1:02d}" for k in range(n - 1, -1, -1)]


def _recent_months(by_month: dict[str, Decimal], n: int) -> list[str]:
    return sorted((m for m, v in by_month.items() if v > 0), reverse=True)[:n]


def build(ctx, today: date) -> FixedReport:
    store = FixedStore(ctx.settings.sources.processed / "fixas.json")
    saved = store.load()
    hidden = set(saved["nao_fixas"])
    weekly = ctx.preferences().sessoes_semanais
    cartoes_root = ctx.settings.sources.cartoes
    payers, parcels, salary_month, problems = _payers(ctx, cartoes_root, ctx.file_cache("cartoes"))

    # cada pagador vai para uma despesa: sua escolha > catálogo > repetição automática
    groups: dict[str, list[Payer]] = defaultdict(list)
    meta: dict[str, tuple[str, str]] = {}  # despesa -> (categoria, origem da decisão)
    tax = ctx.taxonomy()
    for p in payers:
        if p.id in hidden:
            continue
        mine = saved["grupos"].get(p.id)
        group = tax.group(p.category)
        if mine:
            name, category, source = mine, (catalog(mine) or (None, group))[1], "você"
        elif p.category in FIXED_BY_NATURE:
            # a categoria diz que é fixa (Aluguel, Terapia, Streaming...): nome da despesa = categoria,
            # menos assinaturas, que ficam uma por serviço (Spotify, Crunchyroll...)
            name = (catalog(p.name) or (_clean(p.name), None))[0] if group == "Assinaturas" else p.category
            category, source = group, "categoria"
        elif p.recurring and p.recent:
            name, category, source = _clean(p.name), group, "automática"
        else:
            continue
        groups[name].append(p)
        if name not in meta or source == "você":
            meta[name] = (category, source)

    months = _last_months(today, HISTORY_MONTHS)
    items = []
    for name, members in groups.items():
        if not any(p.recent for p in members):
            continue  # todos pararam de cobrar
        by_month: dict[str, Decimal] = defaultdict(Decimal)
        for p in members:
            for month, value in p.by_month.items():
                by_month[month] += value
        recent = _recent_months(by_month, VALUE_MONTHS)
        monthly = (sum((by_month[m] for m in recent), D(0)) / len(recent)).quantize(D("0.01")) if recent else D(0)
        if name in weekly:
            monthly = (weekly[name] * 52 / 12).quantize(D("0.01"))
        last_months = sorted(by_month)[-4:]
        category, source = meta[name]
        if category == "Sem categoria":
            category = next((p.category for p in members if p.category != "Sem categoria"), category)
        items.append(
            Fixed(
                f"grupo:{name}",
                name,
                category,
                tuple(sorted({p.origin for p in members})),
                tuple(sorted({p.how for p in members})),
                tuple((p.id, p.name, p.origin) for p in sorted(members, key=lambda p: p.last_day, reverse=True)),
                monthly,
                sum(1 for m in last_months if by_month[m] > 0),
                len(last_months),
                max(p.last_day for p in members),
                source,
                f"grupo:{name}" in hidden,
                tuple(by_month.get(m, D(0)) for m in months),
            )
        )
    items.sort(key=lambda i: i.monthly, reverse=True)

    grouped = {pid for i in items for pid, _, _ in i.payers}
    candidates = []
    for p in payers:
        if p.id in grouped or not p.recent:
            continue
        recent = _recent_months(p.by_month, 3)
        candidates.append(
            Candidate(
                p.id, p.name, p.origin, p.category, sum((p.by_month[m] for m in recent), D(0)), len(recent), p.last_day
            )
        )
    candidates.sort(key=lambda c: (-c.months, -c.total))
    names = sorted({i.name for i in items} | {n for n, _, _ in CATALOG})
    parcels.sort(key=lambda p: p.ends)
    return FixedReport(today, items, parcels, candidates[:150], names, salary_month, problems, months)
