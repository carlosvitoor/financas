"""Agrupa TODO o dinheiro que passou pela conta, como num extrato explicado.

Cada lançamento cai em um grupo de entrada ("de onde veio") ou de saída ("para onde foi"), e a
soma dos grupos é exatamente o que entrou e o que saiu no extrato. Os grupos usam linguagem do
dia a dia: Salário, Cartões (faturas pagas), Guardado nos cofrinhos, Aluguel/Moradia...
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from financas.modules.conta.classify import IGNORE, OTHER_CARD, Movement, Tag

D = Decimal
CARDS = "Cartões (faturas pagas)"
SAVED = "Guardado nos cofrinhos"
RESCUED = "Resgate dos cofrinhos"
SALARY = "Salário"
SALES = "Mercado Livre (Pix seu)"


MARKED = 'Marcado como "não contar"'
# o que não é gasto nem renda, com o nome do que é
IGNORED_LABELS = {
    Tag.CONSORTIUM: "Crédito do consórcio",
    Tag.LOAN: "Empréstimo recebido",
    Tag.OWN_TRANSFER: "Transferência entre contas suas",
    Tag.RETURNED: "Pix devolvido",
}
OUT_GROUPS = {Tag.CARD_BILL: CARDS, Tag.OTHER_CARD: CARDS, Tag.INVESTMENT: SAVED}
IN_GROUPS = {Tag.SALARY: SALARY, Tag.OWN_SALES: SALES, Tag.INVESTMENT: RESCUED}


def group_of(m: Movement) -> str:
    known = (OUT_GROUPS if m.entry.amount < 0 else IN_GROUPS).get(m.tag)
    if known:
        return known
    if m.entry.amount < 0 and m.category == OTHER_CARD:  # você classificou como fatura de outro cartão
        return CARDS
    if m.category == IGNORE:
        return IGNORED_LABELS.get(m.tag, MARKED)
    return m.group or m.category


def totals(moves: list[Movement]) -> tuple[dict[str, Decimal], dict[str, Decimal], dict[str, int], dict[str, int]]:
    """(entradas por grupo, saídas por grupo, contagem de entradas, contagem de saídas)."""
    ins: dict[str, Decimal] = defaultdict(Decimal)
    outs: dict[str, Decimal] = defaultdict(Decimal)
    n_in: dict[str, int] = defaultdict(int)
    n_out: dict[str, int] = defaultdict(int)
    for m in moves:
        g = group_of(m)
        if m.entry.amount > 0:
            ins[g] += m.entry.amount
            n_in[g] += 1
        else:
            outs[g] += -m.entry.amount
            n_out[g] += 1
    return ins, outs, n_in, n_out
