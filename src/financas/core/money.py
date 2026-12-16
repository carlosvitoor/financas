"""Leitura de valores digitados por pessoas (formulários e planilhas)."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation


def parse_money(value: object) -> Decimal:
    """Aceita números e textos como "16.070,83", "R$ 89,90", "16070.83" e "16.070".

    Levanta ValueError com mensagem legível se não for um valor.
    """
    if isinstance(value, bool):
        raise ValueError("valor inválido")
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    raw = str(value).strip().replace("R$", "").replace(" ", "").replace(" ", "")
    negative = raw.startswith("-")
    raw = raw.lstrip("-")
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", raw):
        raw = raw.replace(".", "")
    try:
        number = Decimal(raw)
    except InvalidOperation:
        raise ValueError(f"{value!r} não é um valor (use, por exemplo, 89,90)") from None
    return (-number if negative else number).quantize(Decimal("0.01"))


def brl_number(value: Decimal | float | int) -> str:
    """1234.5 -> "1.234,50" (para frases que já dizem "R$" antes)."""
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def brl(value: Decimal | float | int) -> str:
    """1234.5 -> "R$ 1.234,50"."""
    return f"R$ {brl_number(value)}"


def to_float(value: Decimal | None) -> float | None:
    """Valor para a API (JSON): em reais, com 2 casas; None continua None."""
    return float(round(value, 2)) if value is not None else None
