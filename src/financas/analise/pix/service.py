"""Mapear Pix (provisório): o papel de cada Pix da conta, base para refazer Negócios.

Dois passos:
1. Pessoas: você diz quem é cada pessoa (cliente, fornecedor, pessoal ou avulsa), por direção,
   com exceção por valor ("R$ 280 da mãe = pessoal"). Isso é o padrão, não a palavra final.
2. Pix um a um: cada Pix ganha um papel calculado, com o motivo, e você corrige só aquele Pix.
   - Pix de um cliente é venda quando o valor é de revenda e há Pix para um fornecedor até 5 dias
     antes ou depois (vários clientes num pedido só: vale a data, não o valor do fornecedor).
     Sem isso, o cliente é seu amigo mandando dinheiro: avulsa, para conferir.
   - Pix de quem você ainda não marcou, com valor de revenda e fornecedor perto: palpite cliente.
   - Valor de revenda: múltiplo de 25 ou 35, mais 0, 10 ou 15 de frete (no histórico, 87% dos
     Pix de compradores; nas outras entradas, 60%: é um sinal, quem decide é quem é a pessoa).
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
from pathlib import Path

from financas.core.errors import AppError
from financas.gastos.api import ENTRADA, PEOPLE, SAIDA, Movement, Tag, amount_key, load_account

D = Decimal
FILE_NAME = "pix_papeis.json"
PIX = "pix"  # seção das correções por Pix no arquivo
PIX_ID_PARTS = 5  # data|direção|pessoa|valor|ordem
ROLES = {"cliente": "Cliente", "fornecedor": "Fornecedor", "pessoal": "Pessoal", "avulsa": "Avulsa"}
BY_DIRECTION = {
    ENTRADA: ("cliente", "pessoal", "avulsa", "fornecedor"),
    SAIDA: ("fornecedor", "pessoal", "cliente"),
}
SKIP = {Tag.OWN_SALES, Tag.OWN_TRANSFER, Tag.RETURNED}
WINDOW = timedelta(days=5)  # fornecedor "perto" de uma venda
UNITS = (D(25), D(35))
FREIGHTS = (D(0), D(10), D(15))

# de onde veio o papel do Pix
YOU, AUTO, CHECK = "você", "automático", "conferir"


class InvalidRoleError(AppError):
    code = "invalid_input"
    http_status = 422


def is_pix(m: Movement) -> bool:
    return m.entry.kind.upper().startswith("PIX") and m.tag not in SKIP


def resale_amount(value: Decimal) -> bool:
    """Valor com cara de revenda: múltiplo de 25 ou 35 (as unidades) mais 0, 10 ou 15 de frete."""
    for freight in FREIGHTS:
        rest = value - freight
        if rest > 0 and any(rest % unit == 0 for unit in UNITS):
            return True
    return False


def suggest(m: Movement) -> str | None:
    """Palpite pelo que a Conta corrente já sabe da pessoa (as categorias que você escolheu lá)."""
    category = m.category.casefold()
    if category.startswith("compradores") or category == "vendas":
        return "cliente"
    if category.startswith("fornecedor"):
        return "fornecedor"
    if m.category == PEOPLE or m.group == "Família" or "ajuda" in category:
        return "pessoal"
    return None


class RoleStore:
    def __init__(self, folder: Path) -> None:
        self._path = folder / FILE_NAME

    def load(self) -> dict[str, dict[str, str]]:
        data = json.loads(self._path.read_text(encoding="utf-8")) if self._path.exists() else {}
        return {s: data.get(s, {}) for s in (ENTRADA, SAIDA, PIX)}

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


def _person_role(rules: dict[str, dict[str, str]], m: Movement) -> str | None:
    by_person = rules[m.direction]
    return by_person.get(amount_key(m.key, m.value)) or by_person.get(m.key)


def _decide(m: Movement, person: str | None, near: list[Near], resale: bool) -> tuple[str | None, str, str]:
    """(papel, origem, motivo) de um Pix sem correção sua."""
    if m.direction == SAIDA or person not in (None, "cliente"):
        return (person, AUTO, "pelo que a pessoa é") if person else (None, "", "")
    if person == "cliente":
        if not near:
            return "avulsa", CHECK, "cliente, mas sem Pix para fornecedor em 5 dias: dinheiro de amigo?"
        if not resale:
            return "avulsa", CHECK, "cliente, mas o valor não é de revenda: dinheiro de amigo?"
        first = near[0]
        return "cliente", AUTO, f"valor de revenda e Pix para {first.name} em {first.day:%d/%m}"
    if near and resale:
        return "cliente", CHECK, f"valor de revenda e Pix para {near[0].name} em {near[0].day:%d/%m}"
    return None, "", ""


def classify_pix(moves: list[Movement], rules: dict[str, dict[str, str]]) -> list[PixLine]:
    pix = sorted((m for m in moves if is_pix(m)), key=lambda m: m.entry.day)
    ids = _ids(pix)
    overrides = rules[PIX]
    # fornecedores: Pix que saíram para quem é fornecedor (ou que você marcou como fornecedor)
    suppliers = [
        Near(m.name, m.value, m.entry.day)
        for m, i in zip(pix, ids, strict=True)
        if m.direction == SAIDA and (overrides.get(i) or _person_role(rules, m)) == "fornecedor"
    ]
    days = [s.day for s in suppliers]
    lines = []
    for m, i in zip(pix, ids, strict=True):
        person = _person_role(rules, m)
        near = []
        if m.direction == ENTRADA:
            near = suppliers[bisect_left(days, m.entry.day - WINDOW) : bisect_right(days, m.entry.day + WINDOW)]
        resale = m.direction == ENTRADA and resale_amount(m.value)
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
    people.sort(key=lambda p: (p.role is not None, -p.total))  # quem falta marcar primeiro, maiores antes
    pix = classify_pix(moves, rules)
    totals: dict[str, dict[str, Decimal]] = {ENTRADA: defaultdict(D), SAIDA: defaultdict(D)}
    for p in pix:
        totals[p.direction][p.role or ""] += p.value
    return PixMap(people, sorted(pix, key=lambda p: p.day, reverse=True), {d: dict(t) for d, t in totals.items()})


def build(ctx) -> tuple[list[str], RoleStore, PixMap]:
    """Conta classificada + seus papéis -> o mapa (com os avisos de leitura dos extratos)."""
    loaded, account = load_account(ctx)
    store = RoleStore(ctx.settings.sources.conta)
    return loaded.problems, store, build_map(account.moves if account else [], store.load())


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


def accept_suggestions(pix_map: PixMap) -> list[tuple[str, str, str | None]]:
    """As regras de pessoa que os palpites viram: da pessoa sem papel e de cada valor com palpite próprio."""
    changes: list[tuple[str, str, str | None]] = []
    for p in pix_map.people:
        if p.suggestion and not p.role:
            changes.append((p.direction, p.key, p.suggestion))
        changes.extend(
            (p.direction, amount_key(p.key, a.value), a.suggestion) for a in p.amounts if a.suggestion and not a.role
        )
    return changes
