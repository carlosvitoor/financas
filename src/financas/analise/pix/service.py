"""Mapear Pix (provisório): o papel de cada Pix da conta, base para refazer Negócios.

Dois passos:
1. Pessoas: quem é cada pessoa (cliente, fornecedor, pessoal ou avulsa), por direção, com
   exceção por valor ("R$ 280 da mãe = pessoal"). Vale o que você marcou ou, se nada, a sugestão
   da Conta corrente (comprador -> cliente), sem precisar aceitar. É o padrão, não a palavra final.
2. Pix um a um: cada Pix ganha um papel calculado, com o motivo, e você corrige só aquele Pix.
   - Pix de um cliente é venda quando o valor é de revenda e há Pix para um fornecedor até 5 dias
     antes ou depois (vários clientes num pedido só: vale a data, não o valor do fornecedor).
     Sem isso, o cliente é seu amigo mandando dinheiro: avulsa, para conferir.
   - Pix de quem você ainda não marcou, com valor de revenda e fornecedor perto: palpite cliente.
   - Valor de revenda: unidades de 25 e/ou 35 (modelos misturados), mais 0, 10 ou 15 de frete.
     É um sinal, não prova: quem decide é quem é a pessoa.
   - Cliente sem lucro: compra a preço de custo (unidades de 25 e/ou 40) e o seu ganho é o frete.
   - Fornecedor que é gasto seu (não da revenda) deve ser marcado como pessoal: não conta como perto.
Guardado em data/conta/pix_papeis.json (fora do git): pessoas por direção e as correções por Pix.

Fica de fora o que não é Pix de/para pessoa: Pix seu entre contas, dinheiro das vendas (Pix seu)
e Pix devolvido que anula um enviado. Pagamento por QR code (empresa) também não entra.
"""

from __future__ import annotations

import json
import os
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from financas.core.errors import AppError
from financas.gastos.api import ENTRADA, PEOPLE, SAIDA, Movement, Tag, amount_key, load_account

D = Decimal
ZERO = Decimal(0)
FILE_NAME = "pix_papeis.json"
PIX = "pix"  # seção das correções por Pix no arquivo
ORDERS = "pedidos"  # seção das anotações dos pedidos (o que é a sobra)
ORDER_CLIENTS = "pedido_clientes"  # seção: pedido -> Pix de clientes que você escolheu
PRICES = "precos"  # seção: cliente -> {"unidade": "35", "frete": "0"} (preço fixo dele; frete vazio = qualquer)
READINGS = "pix_unidades"  # seção: Pix de cliente -> {"unidade": "30,35", "frete": "10"} (a sua leitura dele)
READING_FREIGHTS = (D(0), D(5), D(10), D(15))  # fretes que você pode marcar num Pix
ORDER_FREIGHT = D(30)  # frete de cada pedido ao fornecedor
ORDER_FREIGHTS = (D(30), D(20))  # o frete era 20 no começo de 2026
UNIT_COST = D(25)  # preço de custo por unidade
# tabela do fornecedor: (preço por unidade, mínimo de unidades, máximo de unidades nesse preço)
TIERS = ((D(25), 20, None), (D(30), 10, 19))
MINIMUM, ABOVE, OFF = "minimo", "acima", "fora"  # pedido no mínimo, acima do mínimo, fora da tabela
PICK_DAYS = 7  # clientes candidatos de um pedido: até 7 dias antes ou depois
LATE_DAYS = 3  # quem paga depois: até 3 dias depois do pedido
LATE_FLAG, ASIDE_FLAG = "depois", "aparte"  # marcações do cliente em "precos"
PIX_ID_PARTS = 5  # data|direção|pessoa|valor|ordem
ROLES = {
    "cliente": "Cliente",
    "cliente_custo": "Cliente sem lucro",  # paga o preço de custo; o seu ganho é só o frete
    "fornecedor": "Fornecedor",
    "pessoal": "Pessoal",
    "avulsa": "Avulsa",
}
BY_DIRECTION = {
    ENTRADA: ("cliente", "cliente_custo", "pessoal", "avulsa", "fornecedor"),
    SAIDA: ("fornecedor", "pessoal", "cliente"),
}
CLIENTS = ("cliente", "cliente_custo")
SKIP = {Tag.OWN_SALES, Tag.OWN_TRANSFER, Tag.RETURNED}
UNKNOWN_IN = {"Pix recebido", "Outras entradas"}  # categorias automáticas de quem a Conta não conhece
WINDOW = timedelta(days=5)  # fornecedor "perto" de uma venda
UNITS = (D(30), D(35))  # preços por unidade dos clientes (25 só para quem você liberou, em "precos")
COST_UNITS = (D(25), D(40))  # preços por unidade de quem compra a preço de custo
FREIGHTS = (D(0), D(10), D(15))

# de onde veio o papel do Pix
YOU, AUTO, CHECK = "você", "automático", "conferir"


class InvalidRoleError(AppError):
    code = "invalid_input"
    http_status = 422


def is_pix(m: Movement) -> bool:
    return m.entry.kind.upper().startswith("PIX") and m.tag not in SKIP


Prices = tuple[Decimal, ...]
Fixed = tuple[Prices, Decimal | None]  # preços de um cliente: (por unidade, frete ou None = qualquer)
REST = D(-1)  # frete "o que sobrar": unidades = quantas cabem no valor, o resto é frete
REST_TEXT = "resto"


def fixed_price(prices: dict, key: str) -> Fixed | None:
    """Os preços que você deu a um cliente (ex.: sempre 35 sem frete; ou 25, 30 ou 35), se houver."""
    p = prices.get(key)
    if not p or not p.get("unidade"):
        return None
    units = tuple(sorted({D(x.strip()) for x in str(p["unidade"]).split(",") if x.strip()}))
    freight = p.get("frete")
    if freight == REST_TEXT:
        return units, REST
    return units, (D(str(freight)) if freight not in (None, "") else None)


def rest_units(value: Decimal, units: Prices) -> list[int]:
    """Frete "o que sobrar": quantas unidades do maior preço cabem no valor (ex.: 190 a 35 = 5, frete 15)."""
    count = int(value // max(units))
    return [count] if count > 0 else []


def _units_for(role: str | None, fixed: Fixed | None) -> tuple[Prices, tuple[Decimal, ...]]:
    """(preços por unidade, fretes possíveis) de um Pix de cliente."""
    if fixed:
        units, freight = fixed
        return units, ((freight,) if freight is not None else FREIGHTS)
    return (COST_UNITS if role == "cliente_custo" else UNITS), FREIGHTS


@lru_cache(maxsize=4096)
def unit_counts(amount: Decimal, prices: Prices) -> frozenset[int]:
    """Quantas unidades somam exatamente `amount` usando os preços dados (modelos misturados)."""
    if amount <= 0 or amount != amount.to_integral_value():
        return frozenset()
    total = int(amount)
    steps = [int(p) for p in prices]
    reach: list[set[int]] = [set() for _ in range(total + 1)]
    reach[0].add(0)
    for value in range(1, total + 1):
        for step in steps:
            if value >= step and reach[value - step]:
                reach[value] |= {n + 1 for n in reach[value - step]}
    return frozenset(reach[total])


def resale_amount(value: Decimal, units: Prices = UNITS, freights: tuple[Decimal, ...] = FREIGHTS) -> bool:
    """Valor com cara de revenda: unidades nos preços do cliente (misturados) mais 0, 10 ou 15 de frete.

    Ex.: 365 = 10 x 35 + 15 de frete; 250 = 6 x 30 + 2 x 35. Quem compra a preço de custo usa
    COST_UNITS (25 e/ou 40): 145 = 2 x 25 + 2 x 40 + 15 de frete.
    """
    if freights == (REST,):
        return bool(rest_units(value, units))
    return any(unit_counts(value - freight, units) for freight in freights)


def suggest(m: Movement) -> str | None:
    """Palpite pelo que a Conta corrente já sabe da pessoa (as categorias que você escolheu lá)."""
    category = m.category.casefold()
    if category.startswith("compradores") or category == "vendas":
        return "cliente"
    if category.startswith("fornecedor"):
        return "fornecedor"
    if m.category == PEOPLE or m.group == "Família" or "ajuda" in category:
        return "pessoal"
    # o que sai para quem não é fornecedor da revenda é gasto seu (terapia, jogos...)
    if m.direction == SAIDA:
        return "pessoal"
    # entrada com categoria conhecida que não é venda nem pessoal (seguro, restituição, aposta): avulsa;
    # "Pix recebido"/"Outras entradas" é quem ninguém sabe ainda: fica para você
    return None if m.category in UNKNOWN_IN else "avulsa"


class RoleStore:
    def __init__(self, folder: Path) -> None:
        self._path = folder / FILE_NAME

    def load(self) -> dict[str, dict[str, str]]:
        data = json.loads(self._path.read_text(encoding="utf-8")) if self._path.exists() else {}
        return {s: data.get(s, {}) for s in (ENTRADA, SAIDA, PIX, ORDERS, ORDER_CLIENTS, PRICES, READINGS)}

    def save_many(self, changes: list[tuple[str, str, str | None]]) -> None:
        """changes: (seção, chave, papel); seção = direção (pessoas) ou "pix"; papel None apaga."""
        data = self.load()
        for section, key, role in changes:
            if role:
                data[section][key] = role
            else:
                data[section].pop(key, None)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        body = {s: dict(sorted(r.items())) for s, r in data.items()}
        temp.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self._path)


# ---- pessoas -----------------------------------------------------------------------------


@dataclass
class AmountLine:
    value: Decimal
    count: int
    role: str | None  # regra só deste valor
    suggestion: str | None  # palpite deste valor (quando os valores da pessoa não concordam)


@dataclass
class PersonLine:
    key: str
    name: str
    direction: str
    count: int
    total: Decimal
    last_day: date
    category: str  # categoria de hoje na Conta corrente (a mais comum)
    role: str | None  # quem é (padrão para os Pix dela)
    suggestion: str | None
    amounts: list[AmountLine] = field(default_factory=list)


def _person(key: str, direction: str, moves: list[Movement], rules: dict[str, str]) -> PersonLine:
    latest = max(moves, key=lambda m: m.entry.day)
    role = rules.get(key)
    by_value: dict[Decimal, list[Movement]] = defaultdict(list)
    for m in moves:
        by_value[m.value].append(m)
    # palpite de cada valor; a pessoa só tem palpite quando todos os valores dela concordam
    # (a mãe: R$ 280 é ajuda, os outros valores não -> o palpite fica só nos R$ 280)
    guesses = {}
    for value, ms in by_value.items():
        common = Counter(s for s in map(suggest, ms) if s).most_common(1)
        guesses[value] = common[0][0] if common else None
    distinct = set(guesses.values())
    person_guess = next(iter(distinct)) if len(distinct) == 1 else None
    amounts = [
        AmountLine(value, len(ms), rules.get(amount_key(key, value)), None if person_guess else guesses[value])
        for value, ms in sorted(by_value.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    return PersonLine(
        key,
        latest.name,
        direction,
        len(moves),
        sum((m.value for m in moves), D(0)),
        latest.entry.day,
        Counter(m.category for m in moves).most_common(1)[0][0],
        role,
        None if role else person_guess,
        amounts,
    )


# ---- Pix um a um -------------------------------------------------------------------------


@dataclass
class Near:
    """Pix para fornecedor perto de uma entrada."""

    name: str
    value: Decimal
    day: date


@dataclass
class PixLine:
    id: str  # estável entre leituras: data, direção, pessoa, valor e a ordem entre iguais
    day: date
    direction: str
    key: str
    name: str
    value: Decimal
    category: str  # categoria de hoje na Conta corrente
    person_role: str | None  # o padrão da pessoa (com a exceção por valor)
    role: str | None  # o papel deste Pix
    source: str  # YOU | AUTO | CHECK | "" (sem papel)
    reason: str
    resale_amount: bool
    near: list[Near] = field(default_factory=list)


def _ids(moves: list[Movement]) -> list[str]:
    seen: Counter[str] = Counter()
    out = []
    for m in moves:
        base = f"{m.entry.day.isoformat()}|{m.direction}|{m.key}|{m.value:.2f}"
        seen[base] += 1
        out.append(f"{base}|{seen[base]}")
    return out


def _person_role(known: dict[str, dict[str, str]], m: Movement) -> str | None:
    by_person = known[m.direction]
    return by_person.get(amount_key(m.key, m.value)) or by_person.get(m.key)


def who_is(people: list[PersonLine]) -> dict[str, dict[str, str]]:
    """Quem é cada pessoa (e cada valor dela): o que você marcou ou, se nada, a sugestão da Conta corrente.

    Dinâmico: quem você já tratava como comprador na Conta corrente vira cliente sem precisar aceitar.
    """
    known: dict[str, dict[str, str]] = {ENTRADA: {}, SAIDA: {}}
    for p in people:
        if role := p.role or p.suggestion:
            known[p.direction][p.key] = role
        for a in p.amounts:
            if role := a.role or a.suggestion:
                known[p.direction][amount_key(p.key, a.value)] = role
    return known


def _decide(m: Movement, person: str | None, near: list[Near], resale: bool) -> tuple[str | None, str, str]:
    """(papel, origem, motivo) de um Pix sem correção sua."""
    if m.direction == SAIDA or person not in (None, *CLIENTS):
        return (person, AUTO, "pelo que a pessoa é") if person else (None, "", "")
    if person in CLIENTS:
        if not near:
            return "avulsa", CHECK, "cliente, mas sem Pix para fornecedor em 5 dias: dinheiro de amigo?"
        if not resale:
            return "avulsa", CHECK, "cliente, mas o valor não é de revenda: dinheiro de amigo?"
        first = near[0]
        return person, AUTO, f"valor de revenda e Pix para {first.name} em {first.day:%d/%m}"
    if near and resale:
        return "cliente", CHECK, f"valor de revenda e Pix para {near[0].name} em {near[0].day:%d/%m}"
    return None, "", ""


def classify_pix(
    moves: list[Movement],
    overrides: dict[str, str],
    known: dict[str, dict[str, str]],
    prices: dict | None = None,
) -> list[PixLine]:
    """overrides: suas correções por Pix; known: quem é cada pessoa (ver who_is)."""
    pix = sorted((m for m in moves if is_pix(m)), key=lambda m: m.entry.day)
    ids = _ids(pix)
    # fornecedores: Pix que saíram para quem é fornecedor (ou que você marcou como fornecedor)
    suppliers = [
        Near(m.name, m.value, m.entry.day)
        for m, i in zip(pix, ids, strict=True)
        if m.direction == SAIDA and (overrides.get(i) or _person_role(known, m)) == "fornecedor"
    ]
    days = [s.day for s in suppliers]
    lines = []
    for m, i in zip(pix, ids, strict=True):
        person = _person_role(known, m)
        near = []
        if m.direction == ENTRADA:
            near = suppliers[bisect_left(days, m.entry.day - WINDOW) : bisect_right(days, m.entry.day + WINDOW)]
        units, freights = _units_for(person, fixed_price(prices or {}, m.key))
        resale = m.direction == ENTRADA and resale_amount(m.value, units, freights)
        if i in overrides:
            role, source, reason = overrides[i], YOU, "você marcou este Pix"
        else:
            role, source, reason = _decide(m, person, near, resale)
        lines.append(
            PixLine(
                i,
                m.entry.day,
                m.direction,
                m.key,
                m.name,
                m.value,
                m.category,
                person,
                role,
                source,
                reason,
                resale,
                near,
            )
        )
    return lines


# ---- o mapa ------------------------------------------------------------------------------


@dataclass
class PixMap:
    people: list[PersonLine]
    pix: list[PixLine]
    totals: dict[str, dict[str, Decimal]]  # direção -> papel ("" = sem papel) -> total
    orders: list[Order] = field(default_factory=list)  # pedidos aos fornecedores (ver orders)
    prices: dict = field(default_factory=dict)  # preço fixo por cliente (ver fixed_price)
    sales: list[Sold] = field(default_factory=list)  # Pix de clientes com as quantidades possíveis

    @property
    def pending(self) -> int:
        return sum(1 for p in self.pix if p.role is None)

    @property
    def to_check(self) -> int:
        return sum(1 for p in self.pix if p.source == CHECK)


def build_map(moves: list[Movement], rules: dict[str, dict[str, str]]) -> PixMap:
    groups: dict[tuple[str, str], list[Movement]] = defaultdict(list)
    for m in moves:
        if is_pix(m):
            groups[(m.direction, m.key)].append(m)
    people = [_person(key, direction, ms, rules[direction]) for (direction, key), ms in groups.items()]
    # quem não tem papel nem sugestão primeiro, maiores antes
    people.sort(key=lambda p: (bool(p.role or p.suggestion), -p.total))
    pix = classify_pix(moves, rules[PIX], who_is(people), rules.get(PRICES, {}))
    totals: dict[str, dict[str, Decimal]] = {ENTRADA: defaultdict(D), SAIDA: defaultdict(D)}
    for p in pix:
        totals[p.direction][p.role or ""] += p.value
    return PixMap(people, sorted(pix, key=lambda p: p.day, reverse=True), {d: dict(t) for d, t in totals.items()})


@dataclass
class ResaleMonth:
    month: str
    sales: Decimal = ZERO  # Pix de clientes (com e sem lucro)
    at_cost: Decimal = ZERO  # dos clientes sem lucro (preço de custo)
    suppliers: Decimal = ZERO  # Pix para fornecedores
    sales_count: int = 0
    clients: set[str] = field(default_factory=set)

    @property
    def result(self) -> Decimal:
        return self.sales - self.suppliers


@dataclass
class Party:
    key: str
    name: str
    count: int = 0
    total: Decimal = ZERO
    last_day: date | None = None
    at_cost: bool = False  # cliente sem lucro


@dataclass
class ResaleView:
    """A revenda pelos Pix mapeados: vendas (clientes) x o que foi pago aos fornecedores."""

    months: list[ResaleMonth]
    clients: list[Party]
    suppliers: list[Party]

    @property
    def sales(self) -> Decimal:
        return sum((m.sales for m in self.months), D(0))

    @property
    def suppliers_total(self) -> Decimal:
        return sum((m.suppliers for m in self.months), D(0))

    @property
    def at_cost(self) -> Decimal:
        return sum((m.at_cost for m in self.months), D(0))


def resale_view(pix: list[PixLine]) -> ResaleView:
    months: dict[str, ResaleMonth] = {}
    parties: dict[tuple[str, str], Party] = {}
    for p in pix:
        if p.role not in (*CLIENTS, "fornecedor"):
            continue
        month = months.setdefault(f"{p.day:%Y-%m}", ResaleMonth(f"{p.day:%Y-%m}"))
        is_client = p.direction == ENTRADA and p.role in CLIENTS
        if is_client:
            month.sales += p.value
            month.sales_count += 1
            month.clients.add(p.key)
            if p.role == "cliente_custo":
                month.at_cost += p.value
        elif p.direction == SAIDA and p.role == "fornecedor":
            month.suppliers += p.value
        else:
            continue  # cliente que te pagou numa saída, fornecedor numa entrada: raro, fica fora da conta
        party = parties.setdefault((p.direction, p.key), Party(p.key, p.name))
        party.count += 1
        party.total += p.value
        party.last_day = max(party.last_day or p.day, p.day)
        party.at_cost = party.at_cost or p.role == "cliente_custo"
    by_total = sorted(parties.items(), key=lambda kv: -kv[1].total)
    return ResaleView(
        [months[k] for k in sorted(months)],
        [p for (d, _k), p in by_total if d == ENTRADA],
        [p for (d, _k), p in by_total if d == SAIDA],
    )


@dataclass
class Order:
    """Pedido ao fornecedor lido do Pix: 25 por unidade + 30 de frete; o que não fecha é a sobra."""

    id: str  # o id do Pix
    day: date
    supplier: str
    value: Decimal
    units: int  # o máximo de unidades de 25 que cabe depois do frete
    remainder: Decimal  # o que sobra fora as unidades e o frete (0 = bate)
    note: str  # o que você lembrou que é a sobra
    clients: list[Sold] = field(default_factory=list)  # quem comprou deste pedido
    source: str = ""  # YOU (você escolheu) | AUTO (fechou sozinho) | "" (ainda sem clientes)
    candidates: list[Sold] = field(default_factory=list)  # Pix de clientes livres até 7 dias antes ou depois

    kind: str = OFF  # MINIMUM | ABOVE | OFF
    unit_price: Decimal = ZERO  # 25 (20+ un.) ou 30 (10 a 19 un.)
    freight: Decimal = ORDER_FREIGHT
    parts: list[Decimal] = field(default_factory=list)  # valores dos Pix do mesmo dia juntados neste pedido
    ids: list[str] = field(default_factory=list)  # ids desses Pix (o primeiro é o id do pedido)

    @property
    def matches(self) -> bool:
        return self.kind != OFF

    @property
    def targets(self) -> list[int]:
        return [self.units]

    @property
    def reachable(self) -> set[int]:
        return _reachable(self.clients)

    @property
    def sold(self) -> int | None:
        """O máximo de unidades dos clientes que cabe no pedido (None: passa do pedido ou sem clientes)."""
        fits = [r for r in self.reachable if 0 < r <= self.units]
        return max(fits) if self.clients and fits else None

    @property
    def closes(self) -> bool:
        """Fecha quando os clientes cabem no pedido: o que faltar ficou com você."""
        return self.sold is not None

    @property
    def for_me(self) -> int:
        """Unidades do pedido que ficaram com você (pedido menos o que os clientes levaram)."""
        return self.units - self.sold if self.sold is not None else 0

    @property
    def gap(self) -> int | None:
        """Quantas unidades faltam (+) ou sobram (-) para o pedido fechar com os clientes escolhidos."""
        if not self.clients:
            return None
        return min((t - r for t in self.targets for r in self.reachable), key=abs)


@dataclass
class Sold:
    """Pix de cliente com as quantidades que ele pode ser."""

    id: str
    name: str
    day: date
    value: Decimal
    options: list[int]  # unidades possíveis pelo valor (preço por unidade + frete)
    key: str = ""  # o cliente
    reading: Fixed | None = None  # o preço e o frete que você disse para este Pix (aba Quantidades)
    late: bool = False  # cliente que costuma pagar depois do pedido (até 3 dias)
    aside: bool = False  # cliente à parte: não entra no encaixe automático (só como candidato)
    unnamed: bool = False  # Pix sem nome: vai para o pedido de data mais próxima
    fitted_to: date | None = None  # o pedido em que o encaixe automático pôs este Pix (você pode tirar)


def client_flag(prices: dict, key: str, flag: str) -> bool:
    """Marcação do cliente em "precos" (ex.: "depois", "aparte")."""
    return bool((prices.get(key) or {}).get(flag))


def client_sales(pix: list[PixLine], prices: dict, readings: dict) -> dict[str, Sold]:
    """Pix de clientes com as quantidades possíveis: a sua leitura do Pix vence o preço do cliente."""
    out = {}
    for p in sorted(pix, key=lambda p: p.day):
        if p.direction != ENTRADA or p.role not in CLIENTS:
            continue
        reading = fixed_price(readings, p.id)
        options = unit_options(p.value, p.role, reading or fixed_price(prices, p.key))
        out[p.id] = Sold(
            p.id, p.name, p.day, p.value, options, p.key, reading,
            late=client_flag(prices, p.key, LATE_FLAG),
            aside=client_flag(prices, p.key, ASIDE_FLAG),
            unnamed="SEM NOME" in p.key,
        )  # fmt: skip
    return out


def unit_options(value: Decimal, role: str | None, fixed: Fixed | None = None) -> list[int]:
    """Quantas unidades um Pix de cliente pode ser: 30/35 por unidade (25/40 sem lucro) + 0/10/15 de frete.

    Com os preços do cliente (ex.: sempre 35 sem frete; ou 25, 30 ou 35), só esses contam.
    """
    units, freights = _units_for(role, fixed)
    if freights == (REST,):
        return rest_units(value, units)
    found: set[int] = set()
    for freight in freights:
        found |= unit_counts(value - freight, units)
    return sorted(found)


def _reachable(sold: list[Sold], limit: int = 500) -> set[int]:
    """Totais de unidades possíveis escolhendo uma quantidade para cada Pix (Pix sem leitura não somam)."""
    totals = {0}
    for s in sold:
        if s.options:
            totals = {t + o for t in totals for o in s.options if t + o <= limit}
    return totals


def read_order(value: Decimal) -> tuple[int, Decimal, Decimal] | None:
    """(unidades, preço por unidade, frete) pela tabela do fornecedor; None se o valor não fecha.

    20 ou mais a 25 cada, ou de 10 a 19 a 30 cada, + frete de 30 (20 no começo do ano).
    """
    for freight in ORDER_FREIGHTS:
        rest = value - freight
        for price, low, high in TIERS:
            if rest > 0 and rest % price == 0 and low <= rest / price <= (high or rest / price):
                return int(rest / price), price, freight
    return None


def _order(p: PixLine, notes: dict[str, str]) -> Order:
    rest = p.value - ORDER_FREIGHT
    read = read_order(p.value)
    if read is None:  # fora da tabela: o máximo de unidades de 25 depois do frete, e a sobra
        units = int(rest // UNIT_COST) if rest > 0 else 0
        return Order(p.id, p.day, p.name, p.value, units, rest - UNIT_COST * units, notes.get(p.id, ""))
    units, price, freight = read
    minimum = any(units == low and price == tier for tier, low, _high in TIERS)
    return Order(
        p.id, p.day, p.name, p.value, units, ZERO, notes.get(p.id, ""),
        kind=MINIMUM if minimum else ABOVE, unit_price=price, freight=freight,
    )  # fmt: skip


def _same_day(supplier_pix: list[PixLine], notes: dict[str, str]) -> list[Order]:
    """Pedidos do mesmo fornecedor no mesmo dia viram um pedido só: unidades, valor e frete somados."""
    groups: dict[tuple[str, date], list[Order]] = defaultdict(list)
    for p in supplier_pix:
        groups[(p.key, p.day)].append(_order(p, notes))
    merged = []
    for parts in groups.values():
        first = parts[0]
        first.parts, first.ids = [o.value for o in parts], [o.id for o in parts]
        if len(parts) > 1:
            first.value = sum((o.value for o in parts), ZERO)
            first.units = sum(o.units for o in parts)
            first.remainder = sum((o.remainder for o in parts), ZERO)
            first.freight = sum((o.freight for o in parts), ZERO)
            first.kind = OFF if any(o.kind == OFF for o in parts) else ABOVE
            first.note = " · ".join(o.note for o in parts if o.note)
        merged.append(first)
    return merged


def orders(
    pix: list[PixLine],
    notes: dict[str, str],
    picks: dict[str, list[str]] | None = None,
    prices: dict | None = None,
    readings: dict | None = None,
) -> list[Order]:
    """Cada Pix para fornecedor vira um pedido pela tabela dele, com quem comprou dele.

    picks: os clientes que você escolheu por pedido (vence). O resto é encaixado (ver fit): o cliente
    paga antes ou no dia, então o Pix vai para o próximo pedido; quem paga depois vai para o pedido
    de até 3 dias antes; Pix sem nome vai para o pedido de data mais próxima; cliente à parte não é
    encaixado, só aparece como candidato. Pedido fora da tabela não recebe clientes. Um Pix de
    cliente fica em um pedido só. Do mais recente ao mais antigo.
    """
    picks = picks or {}
    sold = client_sales(pix, prices or {}, readings or {})
    used = {i for ids in picks.values() for i in ids if i in sold}
    supplier_pix = sorted((p for p in pix if p.direction == SAIDA and p.role == "fornecedor"), key=lambda p: p.day)
    out = _same_day(supplier_pix, notes)
    whole = _whole_orders(sold, out)
    for order in out:
        chosen = [i for part in order.ids for i in picks.get(part, [])]
        if any(part in picks for part in order.ids):
            order.clients, order.source = [sold[i] for i in dict.fromkeys(chosen) if i in sold], YOU
    open_ = [o for o in out if o.kind != OFF and o.source != YOU]
    for s in sold.values():
        if s.id in used or (s.aside and s.id not in whole):
            continue
        if order := whole.get(s.id) or fit(s, open_):
            if order.source == YOU:
                continue
            order.clients.append(s)
            order.source = AUTO
            s.fitted_to = order.day
    # candidatos: Pix perto do pedido que você ainda não pôs em pedido nenhum (os encaixados
    # automaticamente em outro pedido também: você pode tirar de lá)
    for order in out:
        if order.kind == OFF and order.source != YOU:
            continue
        mine = {c.id for c in order.clients}
        order.candidates = [
            s
            for s in sold.values()
            if abs((s.day - order.day).days) <= PICK_DAYS and s.id not in used and s.id not in mine
        ]
    return sorted(out, key=lambda o: o.day, reverse=True)


def _whole_orders(sold: dict[str, Sold], orders_: list[Order]) -> dict[str, Order]:
    """Pix de cliente com o valor exato de um pedido perto: ele levou o pedido inteiro, a preço de custo.

    Ex.: pedido de 330 (10 a 30 + 30 de frete) e um cliente paga 330 dois dias depois = as 10 unidades.
    """
    out: dict[str, Order] = {}
    for order in orders_:
        if order.kind == OFF:
            continue
        for s in sold.values():
            if s.value == order.value and s.id not in out and abs((s.day - order.day).days) <= PICK_DAYS:
                s.options = [order.units]
                out[s.id] = order
                break
    return out


def fit(sale: Sold, orders_: list[Order]) -> Order | None:
    """O pedido de um Pix de cliente: o próximo (pagou antes ou no dia); quem paga depois, o de até
    3 dias antes; Pix sem nome, o de data mais próxima."""
    if not orders_:
        return None
    if sale.unnamed:
        return min(orders_, key=lambda o: (abs((o.day - sale.day).days), o.day))
    if sale.late:
        before = [o for o in orders_ if sale.day - timedelta(days=LATE_DAYS) <= o.day <= sale.day]
        if before:
            return max(before, key=lambda o: o.day)
    return next((o for o in sorted(orders_, key=lambda o: o.day) if o.day >= sale.day), None)


def build(ctx) -> tuple[list[str], RoleStore, PixMap]:
    """Conta classificada + seus papéis -> o mapa (com os avisos de leitura dos extratos)."""
    loaded, account = load_account(ctx)
    store = RoleStore(ctx.settings.sources.conta)
    rules = store.load()
    pix_map = build_map(account.moves if account else [], rules)
    pix_map.orders = orders(pix_map.pix, rules[ORDERS], rules[ORDER_CLIENTS], rules[PRICES], rules[READINGS])
    pix_map.prices = rules[PRICES]
    pix_map.sales = list(client_sales(pix_map.pix, rules[PRICES], rules[READINGS]).values())
    return loaded.problems, store, pix_map


def check_role(direction: str, role: str | None) -> None:
    if direction not in BY_DIRECTION:
        raise InvalidRoleError("Direção inválida (use entrada ou saida).")
    if role is not None and role not in BY_DIRECTION[direction]:
        raise InvalidRoleError(f"Papel inválido para {direction}: {role}.")


def rule_key(key: str, value: str | None) -> str:
    """Chave da regra da pessoa: ela inteira ou só um valor dela."""
    if value in (None, ""):
        return key
    try:
        return amount_key(key, D(str(value).replace(",", ".")))
    except ArithmeticError:
        raise InvalidRoleError(f"Valor inválido: {value}.") from None


def pix_direction(pix_id: str) -> str:
    """A direção que está dentro do id do Pix (para conferir o papel)."""
    parts = pix_id.split("|")
    if len(parts) != PIX_ID_PARTS:
        raise InvalidRoleError("Pix inválido.")
    return parts[1]
