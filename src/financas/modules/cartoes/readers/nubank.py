"""Leitura das faturas do cartão Nubank (PDF).

Uma transação por linha: "19 SET •••• 1111 Bestmarket R$ 7,68" (ou sem o final do cartão, nas
compras via NuPay). A seção "TRANSAÇÕES" começa com o subtotal do titular, que é a soma de tudo o
que entrou nesta fatura; a leitura é conferida com ele. O bloco "Pagamentos" (fatura anterior paga,
rotativo) não é gasto. Juros e IOF de atraso/rotativo entram como "IOF e taxas".
"""

from __future__ import annotations

import logging
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.core.readers import Reader
from financas.modules.cartoes.models import Statement, Transaction
from financas.modules.cartoes.readers.itau import merchant_key

MONTHS = {
    m: i for i, m in enumerate(("JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"), 1)
}
_AMOUNT = r"([−-])?R\$\s?(\d{1,3}(?:\.\d{3})*,\d{2})"
_LINE = re.compile(rf"^(\d{{2}}) ([A-Z]{{3}}) (?:•+ (\d{{4}}) )?(.+?) {_AMOUNT}$")
_INSTALLMENT = re.compile(r"\s*-\s*Parcela (\d+)/(\d+)$")
_FEES = re.compile(r"(?i)^(juros|iof|multa|encargos)")


def is_nubank(text: str) -> bool:
    """O rodapé "Nu Pagamentos S.A." só vem nas últimas páginas; nas primeiras, o cabeçalho próprio da fatura."""
    return "Nu Pagamentos S.A." in text or (
        "Período vigente" in text and ("EMISSÃO E ENVIO" in text or "NuPay" in text)
    )


def _money(sign: str | None, value: str) -> Decimal:
    amount = Decimal(value.replace(".", "").replace(",", "."))
    return -amount if sign else amount


def _find(text: str, pattern: str) -> re.Match | None:
    return re.search(pattern, text)


def read_text(path: Path) -> str:
    import pdfplumber

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def parse_statement(path: Path, card: str = "nubank") -> Statement:
    return parse_text(read_text(path), card, path.name)


def parse_text(text: str, card: str = "nubank", file_name: str = "") -> Statement:
    due_m = _find(text, r"Data de vencimento:\s*(\d{2}) ([A-Z]{3}) (\d{4})")
    if not due_m:
        raise ValueError("não achei a data de vencimento da fatura Nubank")
    due = date(int(due_m.group(3)), MONTHS[due_m.group(2)], int(due_m.group(1)))
    closing_m = _find(text, r"EMISSÃO E ENVIO (\d{2}) ([A-Z]{3}) (\d{4})")
    closing = date(int(closing_m.group(3)), MONTHS[closing_m.group(2)], int(closing_m.group(1))) if closing_m else None
    total_m = _find(text, rf"Total a pagar {_AMOUNT}\n")
    limit_m = _find(text, rf"Limite total do cartão de crédito: {_AMOUNT}")
    used_m = _find(text, rf"Limite total {_AMOUNT} {_AMOUNT}")
    next_m = _find(text, rf"Saldo em aberto da próxima fatura {_AMOUNT}")
    future_m = _find(text, rf"Saldo em aberto total {_AMOUNT}")
    limit_total = _money(*limit_m.groups()) if limit_m else None
    statement = Statement(
        card=card,
        bank="Nubank",
        file_name=file_name,
        due=due,
        closing=closing,
        total=_money(*total_m.groups()) if total_m else Decimal(0),
        card_last4=None,
        limit_total=limit_total,
        limit_available=(limit_total - _money(*used_m.groups()[:2])) if limit_total is not None and used_m else None,
        next_installments=_money(*next_m.groups()) if next_m else None,
        future_installments=_money(*future_m.groups()) if future_m else None,
    )

    section, holder_total, cards = "antes", None, set()
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("TRANSAÇÕES DE"):
            section = "compras" if section != "pagamentos" else section
            continue
        if section == "antes":
            continue
        if re.match(rf"^Pagamentos( e Financiamentos)? {_AMOUNT}$", line):
            section = "pagamentos"
            continue
        if section == "compras" and holder_total is None:
            m = re.match(rf"^[A-ZÀ-ú][\w .]+ {_AMOUNT}$", line)
            if m and not _LINE.match(line):
                holder_total = _money(*m.groups())
                continue
        m = _LINE.match(line)
        if not m or section != "compras":
            continue
        day, month, last4, description, sign, value = m.groups()
        amount = _money(sign, value)
        if last4:
            cards.add(last4)
        statement.transactions.append(_transaction(int(day), MONTHS[month], description, amount, due))

    got = statement.spent
    if holder_total is None:
        statement.problems.append(f"{file_name}: não achei o subtotal das transações para conferir.")
    elif got != holder_total:
        statement.problems.append(
            f"{file_name}: soma dos lançamentos lidos (R$ {got}) difere do total impresso (R$ {holder_total})."
        )
    statement.card_last4 = "/".join(sorted(cards)) or None
    return statement


def _transaction(day: int, month: int, description: str, amount: Decimal, due: date) -> Transaction:
    year = due.year - 1 if month > due.month else due.year
    description = re.sub(r"^Antecipada - ", "", description.strip())
    estorno = re.match(r'^Estorno de "?(.*?)"?$', description)
    base = estorno.group(1) if estorno else description
    installment = _INSTALLMENT.search(base)
    name = _INSTALLMENT.sub("", base).strip()
    name = re.sub(r"\s*-\s*NuPay$", "", name)  # "Uber - NuPay" = Uber
    fee = bool(_FEES.match(name))
    return Transaction(
        day=date(year, month, day),
        description=name,
        amount=amount,
        merchant="IOF" if fee else merchant_key(name),
        bank_category="IOF" if fee else None,
        installment=(int(installment.group(1)), int(installment.group(2))) if installment else None,
        kind="iof" if fee else ("estorno" if amount < 0 else "compra"),
    )


READER = Reader(
    id="nubank",
    name="Nubank",
    detects=is_nubank,
    parse=parse_statement,
    meta={"bank": "Nubank", "payment_in_account": r"NU PAGAMENTOS|NUBANK", "name_in_account": r"NU PAGAMENTOS|NUBANK"},
)
