"""Porta de entrada do assunto Revenda: o único caminho pelo qual o resto do sistema o usa."""

from __future__ import annotations

from financas.revenda.registro import SPEC as REVENDA_SPEC
from financas.revenda.registro.payments import ORDER, SALE, ResalePayment, resale_payments

SPECS = (REVENDA_SPEC,)

__all__ = ["ORDER", "REVENDA_SPEC", "SALE", "SPECS", "ResalePayment", "resale_payments"]
