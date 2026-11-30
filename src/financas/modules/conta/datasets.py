"""Lançamentos da conta corrente para a tela "Monte sua visão": um lançamento do extrato por linha."""

from __future__ import annotations

from datetime import date

from financas.core.datasets import BOOL, DATE, MONEY, TEXT, Dataset, DatasetSpec, Field
from financas.modules.conta.analysis import load_account
from financas.modules.conta.classify import ENTRADA, IGNORE


def _load(ctx, today: date) -> Dataset:
    loaded, account = load_account(ctx)
    moves = account.moves if account else []
    rows = [
        {
            "data": m.entry.day,
            "direcao": "Entrada" if m.direction == ENTRADA else "Saída",
            "quem": m.name or m.entry.description or m.entry.kind,
            "tipo": m.entry.kind,
            "categoria": m.category,
            "grupo": m.group or m.category,
            "conta": m.counted,
            "valor": m.value,
            "saldo": m.entry.amount,
        }
        for m in moves
    ]
    fields = [
        Field("data", "Dia", DATE),
        Field("direcao", "Entrada ou saída", TEXT),
        Field("quem", "Para quem / de quem", TEXT),
        Field("tipo", "Tipo no extrato", TEXT, "Pix, boleto, débito..."),
        Field("categoria", "Categoria", TEXT),
        Field("grupo", "Grupo de categoria", TEXT),
        Field("conta", "Conta como entrada/saída", BOOL, f'não: investimento, entre contas ou "{IGNORE}"'),
        Field("valor", "Valor", MONEY, "sempre positivo"),
        Field("saldo", "Efeito no saldo", MONEY, "entrada positiva, saída negativa"),
    ]
    notes = [
        'Fatura de cartão paga aparece aqui como um lançamento só; o detalhe das compras está em "Compras no cartão".'
    ]
    return Dataset(fields, rows, notes, list(loaded.problems))


DATASETS = (DatasetSpec("conta", "Conta corrente", "Cada linha é um lançamento do extrato da conta.", _load),)
