"""O dinheiro da Revenda como aparece no extrato: cada venda recebida e cada pedido pago.

Outras telas usam isto para reconhecer, na conta, o que já é da Revenda (sem conhecer o cadastro por dentro).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from financas.revenda.registro.domain import customer_name, is_self, name_key
from financas.revenda.registro.sources import resale_store

SALE, ORDER = "venda", "pedido"


@dataclass(frozen=True)
class ResalePayment:
    day: date
    kind: str  # SALE (entra) | ORDER (sai)
    amount: Decimal
    who: str  # cliente ou fornecedor, como cadastrado
    pix_names: tuple[str, ...] = ()  # fornecedor: como ele aparece no extrato

    def matches(self, raw_name: str) -> bool:
        """O nome do Pix no extrato é desta pessoa?"""
        if self.kind == SALE:  # o cliente é quem fez o Pix: "MARIA SOUZA DE ALMEIDA" = "Maria Almeida"
            return name_key(customer_name(raw_name)) == name_key(self.who)
        raw = name_key(raw_name)
        names = [name_key(n) for n in self.pix_names] or [name_key(self.who)]
        return any(n and (raw.startswith(n) or n.startswith(raw)) for n in names)


def resale_payments(ctx) -> list[ResalePayment]:
    store = resale_store(ctx)
    orders, sales = store.load()
    suppliers = {name_key(s.name): s for s in store.suppliers()}
    out = [ResalePayment(s.day, SALE, s.received, s.customer) for s in sales if not is_self(s.customer) and s.received]
    for o in orders:
        supplier = suppliers.get(name_key(o.supplier))
        out.append(ResalePayment(o.day, ORDER, o.total, o.supplier, supplier.pix_names if supplier else ()))
    return out
