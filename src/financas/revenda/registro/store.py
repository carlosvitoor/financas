"""Pedidos, vendas e fornecedores da revenda, guardados em data/revenda/revenda.json (fora do git).

Cada gravação lê, muda e grava o arquivo inteiro sob uma trava: duas gravações ao mesmo tempo
(duas abas, dois cliques) não se perdem.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import TypeVar

from financas.revenda.registro.domain import Order, OrderItem, Sale, Supplier, name_key

FILE_NAME = "revenda.json"
ORDERS, SALES, SUPPLIERS = "pedidos", "vendas", "fornecedores"  # seções do arquivo
_LOCK = threading.Lock()
T = TypeVar("T")


def _order_row(o: Order) -> dict:
    return {
        "id": o.id,
        "data": o.day.isoformat(),
        "fornecedor": o.supplier,
        "itens": [
            {"produto": i.product, "quantidade": i.quantity, "custo_unitario": str(i.unit_cost)} for i in o.items
        ],
        "frete": str(o.freight),
        "observacao": o.note,
    }


def _sale_row(s: Sale) -> dict:
    return {
        "id": s.id,
        "data": s.day.isoformat(),
        "cliente": s.customer,
        "produto": s.product,
        "quantidade": s.quantity,
        "preco_unitario": str(s.unit_price),
        "frete": str(s.freight),
        "observacao": s.note,
    }


def _supplier_row(s: Supplier) -> dict:
    return {
        "id": s.id,
        "nome": s.name,
        "custos_unitarios": [str(c) for c in s.unit_costs],
        "frete_min": str(s.freight_min),
        "frete_max": str(s.freight_max),
        "minimo": s.min_units,
        "nomes_pix": list(s.pix_names),
        "observacao": s.note,
    }


class ResaleStore:
    def __init__(self, folder: Path, since: date | None = None) -> None:
        self._path = folder / FILE_NAME
        self._since = since  # pedidos e vendas de antes disso não contam (continuam no arquivo)

    def _read(self) -> dict:
        if not self._path.exists():
            return {"proximo_id": 1, ORDERS: [], SALES: [], SUPPLIERS: []}
        data = json.loads(self._path.read_text(encoding="utf-8"))
        for kind in (ORDERS, SALES, SUPPLIERS):
            data.setdefault(kind, [])
        return data

    def _write(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self._path)

    def _change(self, change: Callable[[dict], T]) -> T:
        """Lê, muda e grava sob a trava. `change` mexe no dicionário e devolve o resultado."""
        with _LOCK:
            data = self._read()
            result = change(data)
            self._write(data)
            return result

    def load(self) -> tuple[list[Order], list[Sale]]:
        data = self._read()
        orders = [
            Order(
                o["id"],
                date.fromisoformat(o["data"]),
                o["fornecedor"],
                tuple(
                    OrderItem(i["produto"], i["quantidade"], Decimal(i["custo_unitario"]))
                    # formato antigo (um produto por pedido): o próprio pedido é o item
                    for i in o.get("itens", [o])
                ),
                Decimal(o["frete"]),
                o.get("observacao", ""),
            )
            for o in data[ORDERS]
        ]
        sales = [
            Sale(
                s["id"],
                date.fromisoformat(s["data"]),
                s["cliente"],
                s["produto"],
                s["quantidade"],
                Decimal(s["preco_unitario"]),
                Decimal(s["frete"]),
                s.get("observacao", ""),
            )
            for s in data[SALES]
        ]
        if self._since:
            orders = [o for o in orders if o.day >= self._since]
            sales = [s for s in sales if s.day >= self._since]
        return orders, sales

    def _save(self, kind: str, record, row: Callable) -> object:
        """Novo (id 0) ganha o próximo id; com id, troca o registro. None se o id não existe."""

        def change(data: dict):
            if record.id == 0:
                saved = replace(record, id=data["proximo_id"])
                data["proximo_id"] += 1
                data[kind].append(row(saved))
                return saved
            index = next((n for n, r in enumerate(data[kind]) if r["id"] == record.id), None)
            if index is None:
                return None
            data[kind][index] = row(record)
            return record

        return self._change(change)

    def save_order(self, order: Order) -> Order | None:
        return self._save(ORDERS, order, _order_row)

    def save_sale(self, sale: Sale) -> Sale | None:
        return self._save(SALES, sale, _sale_row)

    # nomes antigos (gravar sempre um novo)
    def add_order(self, order: Order) -> Order:
        return self.save_order(replace(order, id=0))

    def add_sale(self, sale: Sale) -> Sale:
        return self.save_sale(replace(sale, id=0))

    def suppliers(self) -> list[Supplier]:
        return [
            Supplier(
                s["id"],
                s["nome"],
                tuple(Decimal(c) for c in s.get("custos_unitarios", [])),
                Decimal(s.get("frete_min", "0")),
                Decimal(s.get("frete_max", "0")),
                s.get("minimo", 0),
                tuple(s.get("nomes_pix", [])),
                s.get("observacao", ""),
            )
            for s in self._read()[SUPPLIERS]
        ]

    def save_supplier(self, supplier: Supplier) -> tuple[Supplier, str | None]:
        """Cadastra (id 0) ou altera. Devolve (fornecedor, nome antigo se mudou de nome)."""

        def change(data: dict) -> tuple[Supplier, str | None]:
            saved = supplier
            if saved.id == 0:
                saved = replace(saved, id=data["proximo_id"])
                data["proximo_id"] += 1
            rows = data[SUPPLIERS]
            old = next((r for r in rows if r["id"] == saved.id), None)
            renamed = old["nome"] if old and name_key(old["nome"]) != name_key(saved.name) else None
            if old:
                rows[rows.index(old)] = _supplier_row(saved)
            else:
                rows.append(_supplier_row(saved))
            if renamed:  # os pedidos acompanham o novo nome
                for o in data[ORDERS]:
                    if name_key(o["fornecedor"]) == name_key(renamed):
                        o["fornecedor"] = saved.name
            return saved, renamed

        return self._change(change)

    def remove(self, kind: str, record_id: int) -> bool:
        """Apaga um pedido, uma venda ou um fornecedor cadastrado. False se não existia."""

        def change(data: dict) -> bool:
            kept = [r for r in data[kind] if r["id"] != record_id]
            found = len(kept) < len(data[kind])
            data[kind] = kept
            return found

        return self._change(change)
