"""Compras no cartão para a tela "Monte sua visão": uma compra por linha, já com a sua categoria."""

from __future__ import annotations

from datetime import date

from financas.core.datasets import BOOL, DATE, MONEY, MONTH, NUMBER, TEXT, Dataset, DatasetSpec, Field
from financas.modules.cartoes.analysis import categorize, display_names
from financas.modules.cartoes.api import card_rules, load_cards


def _load(ctx, today: date) -> Dataset:
    loaded = load_cards(ctx)
    spends = categorize(loaded.statements, card_rules(ctx), ctx.taxonomy())
    names = display_names(spends)
    banks = {s.card: s.bank for s in loaded.statements}
    rows = [
        {
            "data": sp.txn.day,
            "fatura": sp.competence,
            "cartao": banks.get(sp.card, sp.card),
            "estabelecimento": names.get(sp.txn.merchant, sp.txn.description),
            "categoria": sp.category,
            "grupo": sp.group or sp.category,
            "tipo": sp.txn.kind,
            "parcelado": sp.txn.installment is not None,
            "internacional": sp.txn.international,
            "valor": sp.txn.amount,
            "parcelas": sp.txn.installment[1] if sp.txn.installment else 1,
        }
        for sp in spends
    ]
    fields = [
        Field("data", "Dia da compra", DATE),
        Field("fatura", "Mês da fatura", MONTH, "vencimento"),
        Field("cartao", "Cartão", TEXT),
        Field("estabelecimento", "Estabelecimento", TEXT),
        Field("categoria", "Categoria", TEXT),
        Field("grupo", "Grupo de categoria", TEXT),
        Field("tipo", "Tipo de lançamento", TEXT, "compra, iof ou estorno"),
        Field("parcelado", "Parcelado", BOOL),
        Field("internacional", "Internacional", BOOL),
        Field("valor", "Valor", MONEY, "estorno entra negativo"),
        Field("parcelas", "Nº de parcelas", NUMBER),
    ]
    notes = ["Parcela entra na fatura em que foi cobrada. O dia é o da compra original."]
    return Dataset(fields, rows, notes, list(loaded.problems))


DATASETS = (DatasetSpec("cartoes", "Compras no cartão", "Cada linha é um lançamento de fatura de cartão.", _load),)
