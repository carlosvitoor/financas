"""Mapear Pix (provisório): o papel de cada pessoa dos Pix da conta, base para refazer Negócios.

Papéis: cliente, fornecedor, pessoal ou avulsa (entrada que não é de cliente nem pessoal).
O papel vale por pessoa e direção (o que entra de alguém é separado do que sai para ela) e pode
ter exceção por valor: "R$ 280 da mãe = pessoal; qualquer outro valor dela = avulsa".
A regra por valor vence a da pessoa. Guardado em data/conta/pix_papeis.json (fora do git).

Fica de fora o que não é Pix de/para pessoa: Pix seu entre contas, dinheiro das vendas (Pix seu)
e Pix devolvido que anula um enviado. Pagamento por QR code (empresa) também não entra.
"""

from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.core.errors import AppError
from financas.gastos.api import ENTRADA, PEOPLE, SAIDA, Movement, Tag, amount_key, load_account

D = Decimal
FILE_NAME = "pix_papeis.json"
ROLES = {"cliente": "Cliente", "fornecedor": "Fornecedor", "pessoal": "Pessoal", "avulsa": "Avulsa"}
BY_DIRECTION = {
    ENTRADA: ("cliente", "pessoal", "avulsa", "fornecedor"),
    SAIDA: ("fornecedor", "pessoal", "cliente"),
}
SKIP = {Tag.OWN_SALES, Tag.OWN_TRANSFER, Tag.RETURNED}


class InvalidRoleError(AppError):
    code = "invalid_input"
    http_status = 422


def is_pix(m: Movement) -> bool:
    return m.entry.kind.upper().startswith("PIX") and m.tag not in SKIP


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
        return {ENTRADA: data.get(ENTRADA, {}), SAIDA: data.get(SAIDA, {})}

    def save_many(self, changes: list[tuple[str, str, str | None]]) -> None:
        """changes: (direção, chave, papel); papel None apaga a regra."""
        data = self.load()
        for direction, key, role in changes:
            if role:
                data[direction][key] = role
            else:
                data[direction].pop(key, None)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        body = {d: dict(sorted(r.items())) for d, r in data.items()}
        temp.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self._path)


@dataclass
class AmountLine:
    value: Decimal
    count: int
    role: str | None  # regra só deste valor
    suggestion: str | None  # palpite deste valor, quando é diferente do da pessoa


@dataclass
class PersonLine:
    key: str
    name: str
    direction: str
    count: int
    total: Decimal
    last_day: date
    category: str  # categoria de hoje na Conta corrente (a mais comum)
    role: str | None  # regra da pessoa
    suggestion: str | None
    pending: int  # Pix ainda sem papel (nem da pessoa nem do valor)
    amounts: list[AmountLine] = field(default_factory=list)


@dataclass
class PixMap:
    people: list[PersonLine]
    totals: dict[str, dict[str, Decimal]]  # direção -> papel ("" = sem papel) -> total
    pix: int
    pending: int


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
        AmountLine(
            value,
            len(ms),
            rules.get(amount_key(key, value)),
            None if person_guess else guesses[value],
        )
        for value, ms in sorted(by_value.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    pending = sum(a.count for a in amounts if not (a.role or role))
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
        pending,
        amounts,
    )


def build_map(moves: list[Movement], rules: dict[str, dict[str, str]]) -> PixMap:
    groups: dict[tuple[str, str], list[Movement]] = defaultdict(list)
    for m in moves:
        if is_pix(m):
            groups[(m.direction, m.key)].append(m)
    people = [_person(key, direction, ms, rules[direction]) for (direction, key), ms in groups.items()]
    totals: dict[str, dict[str, Decimal]] = {ENTRADA: defaultdict(D), SAIDA: defaultdict(D)}
    for p in people:
        for a in p.amounts:
            totals[p.direction][a.role or p.role or ""] += a.value * a.count
    people.sort(key=lambda p: (p.pending == 0, -p.total))  # o que falta mapear primeiro, maiores antes
    return PixMap(
        people,
        {d: dict(t) for d, t in totals.items()},
        sum(p.count for p in people),
        sum(p.pending for p in people),
    )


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
    """Chave da regra: a pessoa inteira ou só um valor dela."""
    if value in (None, ""):
        return key
    try:
        return amount_key(key, D(str(value).replace(",", ".")))
    except ArithmeticError:
        raise InvalidRoleError(f"Valor inválido: {value}.") from None


def accept_suggestions(pix_map: PixMap) -> list[tuple[str, str, str | None]]:
    """As regras que os palpites viram: da pessoa sem papel e de cada valor com palpite próprio."""
    changes: list[tuple[str, str, str | None]] = []
    for p in pix_map.people:
        if p.suggestion and not p.role:
            changes.append((p.direction, p.key, p.suggestion))
        changes.extend(
            (p.direction, amount_key(p.key, a.value), a.suggestion) for a in p.amounts if a.suggestion and not a.role
        )
    return changes
