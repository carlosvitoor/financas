"""Classificação dos lançamentos da conta: o que é saída, o que é entrada e o que não conta.

O cuidado principal é não contar nada duas vezes. Salário (vem dos holerites), faturas dos cartões
que têm aba em Cartões (as compras já estão lá), investimentos e transferências entre contas suas
ficam fora da conta. Cada lançamento leva um marcador (`Tag`) dizendo o que ele é; o texto do motivo
é só para exibir e pode mudar sem quebrar nada. O resto vira saída ou entrada com uma categoria, que você corrige por
destinatário/origem (vale para todos os lançamentos dele, passados e futuros).

Tudo aqui é função pura.
"""

from __future__ import annotations

import re
import statistics
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum

from financas.core.categorias import Taxonomy
from financas.modules.conta.models import Entry

D = Decimal
ENTRADA, SAIDA = "entrada", "saida"
IGNORE = "Não contar"
UNCATEGORIZED = "Sem categoria"
PEOPLE = "Pix para pessoas"
OWN_IN, OWN_OUT = "Pix de outra conta sua", "Pix para outra conta sua"
OTHER_CARD = "Fatura de outro cartão"


class Tag(str, Enum):
    """O que o lançamento é, para as outras telas (o motivo em texto é só para exibir)."""

    NONE = ""
    SALARY = "salario"  # salário: confere com os holerites
    OWN_SALES = "pix_seu_vendas"  # Pix seu que entra: dinheiro das vendas (Mercado Livre)
    OWN_TRANSFER = "entre_contas"  # Pix para outra conta sua, ida e volta
    INVESTMENT = "investimento"  # aplicação/resgate (cofrinho, CDB...)
    CARD_BILL = "fatura"  # fatura de cartão com aba em Cartões (`card` diz qual)
    OTHER_CARD = "outro_cartao"  # fatura de cartão sem aba
    CONSORTIUM = "consorcio"  # crédito do consórcio
    LOAN = "emprestimo"  # empréstimo recebido
    MARKETPLACE = "repasse_marketplace"  # repasse do Mercado Pago/Livre
    RETURNED = "devolvido"  # Pix devolvido que anula um enviado
    MARKED = "marcado"  # você marcou "não contar"


@dataclass(frozen=True)
class CardIssuer:
    """Cartão com aba em Cartões, como o leitor da fatura descreve o banco."""

    id: str  # pasta/leitor, ex.: "itau"
    bank: str  # "Itaú"
    payment: str  # padrão do pagamento da fatura no extrato
    name: str  # padrão do nome do banco num boleto/QR


# (direção, padrão no "tipo + descrição" normalizado, categoria, motivo, marcador). A primeira que casar vence.
# Motivo só importa para IGNORE: aparece na tela em "Fora da conta".
Rule = tuple[str | None, str, str, str, Tag]
DEFAULT_RULES: tuple[Rule, ...] = (
    (ENTRADA, r"^SALARIO\b", IGNORE, "Salário: já entra pelos holerites", Tag.SALARY),
    (
        None,
        r"COFRINHO|APLICACAO|RESGATE|\bCDB\b|\bLCI\b|\bLCA\b|TESOURO",
        IGNORE,
        "Investimento: dinheiro guardado ou resgatado, não é gasto nem renda",
        Tag.INVESTMENT,
    ),
    (ENTRADA, r"AQUISICAOBEM|CONSORCIO", IGNORE, "Crédito do consórcio: não é renda", Tag.CONSORTIUM),
    (ENTRADA, r"CONSIGNADO|EMPRESTIMO", IGNORE, "Empréstimo recebido: não é renda", Tag.LOAN),
    (
        ENTRADA,
        r"MERCADO ?PAGO|MERCADO ?LIVRE|MERCADOPAGO",
        IGNORE,
        "Repasse do Mercado Livre: o lucro já conta na aba Mercado Livre",
        Tag.MARKETPLACE,
    ),
    (
        SAIDA,
        r"^PAGAMENTO DE FATURA|NU PAGAMENTOS|BRADESCARD|SMILES|PLATINUM|\bVISA\b|MASTERCARD|PLAYERS BANK",
        OTHER_CARD,
        "",
        Tag.OTHER_CARD,
    ),
)
# Depois das regras acima, vale a lista de categorias (core/categorias.py): palavras e padrões de
# cada categoria, iguais para extrato e cartões. Por último, o que sobra:
FALLBACK_RULES: tuple[Rule, ...] = (
    (ENTRADA, r"^PIX DEVOLVIDO|ESTORNO", "Estornos", "", Tag.NONE),
    (ENTRADA, r"^PIX RECEBIDO", "Pix recebido", "", Tag.NONE),
)
COMPANY = re.compile(r"\b(LTDA|S ?A|SA|ME|EIRELI|INSTITUICAO|PAGAMENTO|PAGAMENTOS|BANCO|COMERCIO|SERVICOS|BRASIL)\b")


def norm(text: str) -> str:
    """Contraparte comparável: sem acento, maiúscula, sem números longos (contrato, telefone, CNPJ)."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()
    plain = re.sub(r"\d{4,}", " ", plain)
    plain = re.sub(r"[^A-Z0-9 ]+", " ", plain)
    return " ".join(t for t in plain.split() if re.search(r"[A-Z]", t))


def _display(text: str) -> str:
    """Nome legível: "DA ELETROPAULO 11112222" -> "Eletropaulo"; siglas com ponto ficam como estão."""
    text = re.sub(r"^DA\s+", "", re.sub(r"\d{4,}", "", text)).strip()
    small = {"de", "da", "do", "dos", "das", "e"}
    out = []
    for i, w in enumerate(text.split()):
        if i and w.lower() in small:
            out.append(w.lower())
        elif any(ch in w for ch in "./-") or (len(w) <= 2 and w.isalpha() and i):
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out) or text


@dataclass(frozen=True)
class Movement:
    entry: Entry
    key: str  # contraparte (regra do usuário vale por contraparte + direção)
    name: str
    direction: str  # ENTRADA | SAIDA
    category: str  # categoria ou IGNORE
    source: str  # "você" | "automática" | "—"
    reason: str  # por que não conta (quando IGNORE)
    by_amount: bool = False  # extrato sem nome: contraparte deduzida pelo valor
    group: str = ""  # grupo da categoria (Moradia, Locomoção...); "" quando não conta
    tag: Tag = Tag.NONE  # o que o lançamento é (salário, fatura, investimento...)
    card: str = ""  # Tag.CARD_BILL: id do cartão (ex.: "itau")
    card_name: str = ""  # Tag.CARD_BILL: nome do banco (ex.: "Itaú")

    @property
    def month(self) -> str:
        return f"{self.entry.day:%Y-%m}"

    @property
    def value(self) -> Decimal:
        return abs(self.entry.amount)

    @property
    def counted(self) -> bool:
        return self.category != IGNORE


def _canonical(keys: set[str]) -> dict[str, str]:
    """Junta variações truncadas do mesmo nome ("ADMINISTRADORA EXEMP" -> "ADMINISTRADORA EXEMPLO")."""
    mapping = {}
    ordered = sorted(keys, key=len, reverse=True)
    for k in ordered:
        mapping[k] = next((longer for longer in ordered if len(longer) > len(k) >= 8 and longer.startswith(k)), k)
    return mapping


# Fatura de cartão: (id do cartão, vencimento, total). Serve para reconhecer o Pix QR em seu nome
# que paga a fatura (o QR da fatura mostra o titular, não o banco).
Bill = tuple[str, date, Decimal]
BILL_WINDOW = 10  # dias em torno do vencimento


@dataclass(frozen=True)
class Decision:
    category: str
    source: str = "automática"
    reason: str = ""
    tag: Tag = Tag.NONE
    card: CardIssuer | None = None


def _bill_reason(card: CardIssuer) -> str:
    return f"Fatura do cartão {card.bank}: as compras já estão em Cartões"


def card_bill(entry: Entry, bills: tuple[Bill, ...], cards: tuple[CardIssuer, ...]) -> CardIssuer | None:
    """Boleto/QR com o nome do banco e o valor exato de uma fatura perto do vencimento."""
    text = norm(f"{entry.kind} {entry.description}")
    by_id = {c.id: c for c in cards}
    for card_id, due, total in bills:
        card = by_id.get(card_id)
        if (
            card
            and -entry.amount == total
            and abs((entry.day - due).days) <= BILL_WINDOW
            and re.search(card.name, text)
        ):
            return card
    return None


def _first(rules: tuple[Rule, ...], text: str, direction: str) -> Decision | None:
    for rule_direction, pattern, category, reason, tag in rules:
        if rule_direction in (None, direction) and re.search(pattern, text):
            return Decision(category, reason=reason, tag=tag)
    return None


def default_rule(
    entry: Entry,
    direction: str,
    holder: str,
    cards: tuple[CardIssuer, ...] = (),
    bills: tuple[Bill, ...] = (),
    tax: Taxonomy | None = None,
) -> Decision:
    """O que o lançamento é pelas regras padrão (sem as suas)."""
    text = norm(f"{entry.kind} {entry.description}")
    if direction == SAIDA:
        card = card_bill(entry, bills, cards) or next((c for c in cards if re.search(c.payment, text)), None)
        if card:
            return Decision(IGNORE, reason=_bill_reason(card), tag=Tag.CARD_BILL, card=card)
    if holder and holder in norm(entry.description):
        if direction == ENTRADA:  # o que entra de outra conta sua é o dinheiro das vendas
            return Decision(
                IGNORE,
                reason="Pix seu (dinheiro do Mercado Livre): o lucro já conta na aba Mercado Livre",
                tag=Tag.OWN_SALES,
            )
        return Decision(IGNORE, reason="Pix para outra conta sua: não é gasto", tag=Tag.OWN_TRANSFER)
    if found := _first(DEFAULT_RULES, text, direction):
        return found
    if tax is not None and (
        known := tax.match(entry.description or entry.kind, direction) or tax.match(text, direction)
    ):
        return Decision(known)
    if found := _first(FALLBACK_RULES, text, direction):
        return found
    if (
        direction == SAIDA
        and entry.kind.startswith("PIX ENVIADO")
        and entry.description
        and not COMPANY.search(norm(entry.description))
    ):
        return Decision(PEOPLE)
    return Decision(UNCATEGORIZED if direction == SAIDA else "Outras entradas", source="—")


def classify(
    entries: list[Entry],
    rules: dict[str, dict[str, str]],
    holder: str = "",
    cards: tuple[CardIssuer, ...] = (),
    bills: tuple[Bill, ...] = (),
    tax: Taxonomy | None = None,
) -> list[Movement]:
    tax = tax or Taxonomy.load()
    """Classifica todos os lançamentos (de todos os extratos, em ordem de data)."""
    holder_key = norm(holder)
    named = {norm(e.description) for e in entries if e.description}
    canon = _canonical(named)

    # extrato sem nome (o Itaú às vezes só repete o tipo): usa o mesmo valor de uma contraparte conhecida
    by_value: dict[tuple[str, Decimal], set[str]] = defaultdict(set)
    for e in entries:
        if e.description:
            by_value[(e.kind, e.amount)].add(canon[norm(e.description)])
    names: dict[str, str] = {}
    for e in entries:
        if e.description:
            k = canon[norm(e.description)]
            if len(e.description) >= len(names.get(k, "")):
                names[k] = e.description

    out: list[Movement] = []
    for e in entries:
        direction = ENTRADA if e.amount > 0 else SAIDA
        by_amount = False
        if e.description:
            key = canon[norm(e.description)]
            name = _display(names[key])
        else:
            guesses = by_value.get((e.kind, e.amount), set())
            if len(guesses) == 1:
                key, by_amount = next(iter(guesses)), True
                name = _display(names[key])
            else:
                # cada lançamento sem nome tem a própria regra (dá para classificar um a um)
                key = f"{norm(e.kind)} SEM NOME {e.day:%Y%m%d} {abs(e.amount)}"
                name = f"{_display(e.kind).capitalize()} sem nome ({e.day:%d/%m})"
        # regra por valor ("CHAVE@280.00": só os Pix desse valor) vence a regra da pessoa inteira
        mine = rules.get(direction, {}).get(amount_key(key, e.amount)) or rules.get(direction, {}).get(key)
        if mine:
            decision = (
                Decision(IGNORE, "você", "Você marcou para não contar", Tag.MARKED)
                if mine == IGNORE
                else Decision(tax.resolve(mine, direction), "você")
            )
        else:
            lookup = e if not by_amount else replace(e, description=names[key])
            decision = default_rule(lookup, direction, holder_key, cards, bills, tax)
        category = decision.category
        out.append(
            Movement(
                e,
                key,
                name,
                direction,
                category,
                decision.source,
                decision.reason,
                by_amount,
                "" if category == IGNORE else tax.group(category, direction),
                decision.tag,
                decision.card.id if decision.card else "",
                decision.card.bank if decision.card else "",
            )
        )
    return _round_trips(_cancel_returns(out), holder_key)


def amount_key(key: str, amount: Decimal) -> str:
    """Chave de regra que vale só para um valor da contraparte (ex.: a ajuda fixa de R$ 280 da mãe)."""
    return f"{key}@{abs(amount):.2f}"


def _cancel_returns(moves: list[Movement]) -> list[Movement]:
    """Pix devolvido com o mesmo valor e a mesma pessoa de um Pix enviado: os dois saem da conta."""
    moves = list(moves)
    used: set[int] = set()
    for i, m in enumerate(moves):
        if not m.entry.kind.startswith("PIX DEVOLVIDO") or m.source == "você":
            continue
        for j in range(i - 1, -1, -1):
            o = moves[j]
            if (
                j not in used
                and o.direction == SAIDA
                and o.key == m.key
                and o.value == m.value
                and m.entry.day - o.entry.day <= timedelta(days=60)
            ):
                used |= {i, j}
                reason = "Pix devolvido: a saída e a devolução se anulam"
                moves[i] = replace(m, category=IGNORE, reason=reason, source="automática", tag=Tag.RETURNED)
                if o.source != "você":
                    moves[j] = replace(o, category=IGNORE, reason=reason, source="automática", tag=Tag.RETURNED)
                break
    return moves


ROUND_TRIP_DAYS = 3


def _round_trips(moves: list[Movement], holder: str) -> list[Movement]:
    """Pix seu que sai e volta (quase o mesmo valor, em até 3 dias): é ida e volta entre contas suas."""
    if not holder:
        return moves
    moves = list(moves)
    own = [i for i, m in enumerate(moves) if m.source != "você" and holder in norm(m.entry.description)]
    used: set[int] = set()
    for i in own:
        if moves[i].direction != SAIDA or i in used:
            continue
        for j in own:
            o = moves[j]
            if (
                j not in used
                and o.direction == ENTRADA
                and abs((o.entry.day - moves[i].entry.day).days) <= ROUND_TRIP_DAYS
                and abs(o.value - moves[i].value) <= max(D("1.00"), moves[i].value * D("0.01"))
            ):
                used |= {i, j}
                reason = "Ida e volta entre contas suas: não é entrada nem saída"
                moves[i] = replace(moves[i], category=IGNORE, reason=reason, source="automática", tag=Tag.OWN_TRANSFER)
                moves[j] = replace(o, category=IGNORE, reason=reason, source="automática", tag=Tag.OWN_TRANSFER)
                break
    return moves


@dataclass(frozen=True)
class Recurring:
    key: str
    name: str
    category: str
    monthly: Decimal  # valor típico por mês (mediana)
    months: int  # em quantos dos últimos meses apareceu


def recurring(moves: list[Movement], months: list[str], window: int = 4, minimum: int = 3) -> list[Recurring]:
    """Saídas que se repetem (aluguel, contas, consórcio...): aparecem em `minimum` dos últimos `window` meses."""
    recent = months[-window:]
    if len(recent) < minimum:
        return []
    totals: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    info: dict[str, Movement] = {}
    for m in moves:
        if m.direction == SAIDA and m.counted and m.month in recent:
            totals[m.key][m.month] += m.value
            info[m.key] = m
    found = []
    for key, by_month in totals.items():
        if len(by_month) >= minimum:
            last = info[key]
            found.append(
                Recurring(
                    key,
                    last.name,
                    last.category,
                    D(str(statistics.median(by_month.values()))).quantize(D("0.01")),
                    len(by_month),
                )
            )
    return sorted(found, key=lambda r: r.monthly, reverse=True)
