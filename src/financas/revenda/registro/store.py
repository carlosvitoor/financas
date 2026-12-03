"""Pedidos e vendas da revenda, guardados em data/revenda/revenda.json (fora do git)."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.revenda.registro.domain import Order, OrderItem, Sale

FILE_NAME = "revenda.json"


class ResaleStore:
    def __init__(self, folder: Path) -> None:
        self._path = folder / FILE_NAME

    def _read(self) -> dict:
        if not self._path.exists():
            return {"proximo_id": 1, "pedidos": [], "vendas": []}
        return json.loads(self._path.read_text(encoding="utf-8"))

    def _write(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self._path)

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
            for o in data["pedidos"]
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
            for s in data["vendas"]
        ]
        return orders, sales

    def add_order(self, order: Order) -> Order:
        data = self._read()
        saved = replace(order, id=data["proximo_id"])
        data["proximo_id"] += 1
        data["pedidos"].append(
            {
                "id": saved.id,
                "data": saved.day.isoformat(),
                "fornecedor": saved.supplier,
                "itens": [
                    {"produto": i.product, "quantidade": i.quantity, "custo_unitario": str(i.unit_cost)}
                    for i in saved.items
                ],
                "frete": str(saved.freight),
                "observacao": saved.note,
            }
        )
        self._write(data)
        return saved

    def add_sale(self, sale: Sale) -> Sale:
        data = self._read()
        saved = replace(sale, id=data["proximo_id"])
        data["proximo_id"] += 1
        data["vendas"].append(
            {
                "id": saved.id,
                "data": saved.day.isoformat(),
                "cliente": saved.customer,
                "produto": saved.product,
                "quantidade": saved.quantity,
                "preco_unitario": str(saved.unit_price),
                "frete": str(saved.freight),
                "observacao": saved.note,
            }
        )
        self._write(data)
        return saved

    def remove(self, kind: str, record_id: int) -> bool:
        """Apaga um pedido ("pedidos") ou uma venda ("vendas"). False se não existia."""
        data = self._read()
        kept = [r for r in data[kind] if r["id"] != record_id]
        if len(kept) == len(data[kind]):
            return False
        data[kind] = kept
        self._write(data)
        return True
