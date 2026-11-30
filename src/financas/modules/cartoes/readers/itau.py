"""Leitura das faturas do cartão Itaú (PDF).

As páginas podem ter duas colunas de lançamentos, e a esquerda é mais larga que a metade da
página. Por isso cada página é cortada pelas coordenadas reais (pdfplumber), logo antes das datas
da coluna direita, e cada coluna é lida como um fluxo de texto. Um bloco de compras que termina
em "Próxima fatura" é o quadro de parcelas das próximas faturas (não conta como gasto).
A leitura é conferida com "Total dos lançamentos atuais" e "Próxima fatura".
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.core.money import parse_money
from financas.core.readers import Reader
from financas.modules.cartoes.models import Statement, Transaction

# data, descrição e o PRIMEIRO valor depois dela (o resto da linha pode ser texto da outra coluna)
_TXN = re.compile(r"^(\d{2})/(\d{2})(?!/)\s*(\D.*?)\s+(-\s?)?(\d{1,3}(?:\.\d{3})*,\d{2})(?:\s+[^\d\s-].*)?$")
_INSTALLMENT = re.compile(r"\s*(\d{2})\s*/\s*(\d{2})$")
_MONEY = r"(-?\d{1,3}(?:\.\d{3})*,\d{2})"


def is_itau(text: str) -> bool:
    """Fatura do Itaú: com boleto ("Banco Itaú", "ITAU UNIBANCO") ou em débito automático (sem boleto, só
    "Total desta fatura" e as menções ao app/site Itaú)."""
    flat = _plain(_flat(text)).upper()
    return "ITAUUNIBANCO" in flat or "BANCOITAU" in flat or ("TOTALDESTAFATURA" in flat and "ITAU" in flat)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def _flat(text: str) -> str:
    return re.sub(r"\s+", "", text)


def merchant_key(description: str) -> str:
    """Chave estável do estabelecimento, igual nos dois layouts de fatura do Itaú.

    Sem espaços, acentos, pontuação, parcela e números longos; sem a palavra repetida do início
    ("Google GOOGLE*ONE" = "Google One"); só os 10 primeiros caracteres, porque a cidade às vezes
    vem colada no fim ("EBN*CRUNCHYROCURITIBA" = "EBN *CRUNCHYROLL").
    """
    text = _plain(_INSTALLMENT.sub("", description.strip())).upper()
    words = text.split()
    if len(words) > 1 and re.sub(r"\W", "", words[1]).startswith(re.sub(r"\W", "", words[0])):
        text = " ".join(words[1:])
    text = re.sub(r"\d{4,}", "", text)
    text = re.sub(r"[^A-Z0-9]", "", text)
    return text[:10] or "?"


def _money(text: str) -> Decimal:
    return parse_money(text.replace(" ", ""))


# -- leitura ------------------------------------------------------------------------------


def read_columns(path: Path) -> tuple[str, list[list[str]]]:
    """(texto corrido para o cabeçalho, colunas de texto na ordem de leitura)."""
    import pdfplumber

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    plain_parts: list[str] = []
    columns: list[list[str]] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            plain_parts.append(page.extract_text() or "")
            words = page.extract_words()
            right = [w["x0"] for w in _column_starts(words) if w["x0"] > page.width * 0.4]
            if right:
                split = min(right) - 3
                halves = [(0, split), (split, page.width)]
            else:
                halves = [(0, page.width)]
            for x0, x1 in halves:
                text = page.crop((x0, 0, x1, page.height)).extract_text() or ""
                columns.append(text.splitlines())
    return "\n".join(plain_parts), columns


def _column_starts(words: list[dict]) -> list[dict]:
    """Datas que começam um lançamento: primeira palavra da linha ou logo depois de um valor.

    Assim o número da parcela no meio da descrição ("PETZ LOJA 07/12") não vira coluna.
    """
    starts = []
    for index, word in enumerate(words):
        if not re.fullmatch(r"\d{2}/\d{2}", word["text"]):
            continue
        before = [w for w in words[:index] if abs(w["top"] - word["top"]) < 2 and w["x1"] <= word["x0"]]
        previous = max(before, key=lambda w: w["x1"], default=None)
        if previous is None or re.search(r",\d{2}$", previous["text"]):
            starts.append(word)
    return starts


def parse_statement(path: Path, card: str = "itau") -> Statement:
    plain, columns = read_columns(path)
    return parse_columns(plain, columns, card=card, file_name=path.name)


def parse_columns(plain: str, columns: list[list[str]], card: str = "itau", file_name: str = "") -> Statement:
    flat = _flat(plain)
    due = _find_date(flat, r"Vencimento:(\d{2})/(\d{2})/(\d{4})")
    if due is None:
        raise ValueError("não encontrei o vencimento da fatura")
    closing = _find_date(flat, r"Emiss[ãa]o:(\d{2})/(\d{2})/(\d{4})")
    card_number = re.search(r"Cart[ãa]o\d{4}\.X{4}\.X{4}\.(\d{4})", flat) or re.search(r"\(final(\d{4})\)", flat)
    statement = Statement(
        card=card,
        bank="Itaú",
        file_name=file_name,
        due=due,
        closing=closing,
        total=_find_money(flat, r"Totaldestafatura" + _MONEY) or Decimal(0),
        card_last4=card_number.group(1) if card_number else None,
        limit_total=_find_money(flat, r"Limitetotaldecr[ée]dito" + _MONEY),
        limit_available=_find_money(flat, r"Limitedispon[íi]vel" + _MONEY),
        next_installments=_find_money(flat, r"Pr[óo]ximafatura" + _MONEY),
        future_installments=_find_money(flat, r"Totalparapr[óo]ximasfaturas" + _MONEY),
    )
    reference = closing or due
    current, future = _read_columns(columns, reference)
    iof = _find_money(flat, r"RepassedeIOFemR\$" + _MONEY)
    if iof:
        current.append(Transaction(reference, "IOF de compras internacionais", iof, "IOF", "IOF", kind="iof"))
    statement.transactions = current
    statement.future = future
    _check(statement, flat)
    return statement


def _find_date(flat: str, pattern: str) -> date | None:
    match = re.search(pattern, flat)
    return date(int(match.group(3)), int(match.group(2)), int(match.group(1))) if match else None


def _find_money(flat: str, pattern: str) -> Decimal | None:
    match = re.search(pattern, flat)
    return _money(match.group(1)) if match else None


def _read_columns(columns: list[list[str]], reference: date) -> tuple[list[Transaction], list[Transaction]]:
    """Lê as colunas em ordem. O quadro de parcelas futuras começa no título "Compras parceladas"
    e pode continuar na coluna seguinte: só termina em "Próxima fatura"."""
    current: list[Transaction] = []
    future: list[Transaction] = []
    in_future = False
    international = False
    for lines in columns:
        last: Transaction | None = None
        for raw in lines:
            segment = raw.strip()
            flat = _flat(segment)
            if not segment:
                continue
            if re.search(r"(?i)comprasparceladas", flat):
                in_future, international, last = True, False, None
                continue
            if "ESTABELECIMENTO" in flat.upper() or re.search(
                r"(?i)Lan[çc]amentos:|Lan[çc]amentosinternacionais", flat
            ):
                international = bool(re.search(r"(?i)internacionais", flat)) or (
                    international and "ESTABELECIMENTO" in flat.upper()
                )
                last = None
                continue
            if re.match(r"(?i)Pr[óo]ximafatura" + _MONEY, flat):  # pode vir colada com texto da outra coluna
                in_future, last = False, None
                continue
            if re.match(r"(?i)Total", flat):
                international = international and not re.search(r"(?i)Totaltransa", flat)
                last = None
                continue
            txn = _transaction(segment, reference, international)
            if txn is not None:
                if txn.kind != "pagamento":
                    (future if in_future else current).append(txn)
                last = txn if txn.kind != "pagamento" else None
                continue
            if last is not None and last.bank_category is None and not last.international:
                category = _category(segment)
                if category:
                    target = future if in_future else current
                    target[-1] = last = Transaction(**{**last.__dict__, "bank_category": category})
    return current, future


def _transaction(segment: str, reference: date, international: bool) -> Transaction | None:
    match = _TXN.match(segment)
    if not match:
        return None
    day, month, description, minus, value = match.groups()
    value = f"-{value}" if minus else value
    description = " ".join(description.split())
    amount = _money(value)
    installment = _INSTALLMENT.search(description)
    # pagamento da fatura anterior não é gasto; "PAGAMENTO*Loja 290,00" (positivo) é compra
    is_payment = bool(re.match(r"(?i)pagamento", description)) and amount < 0
    return Transaction(
        day=_year(int(day), int(month), reference),
        description=_INSTALLMENT.sub("", description).strip(),
        amount=amount,
        merchant=merchant_key(description),
        bank_category=None,
        installment=(int(installment.group(1)), int(installment.group(2))) if installment else None,
        international=international,
        kind="pagamento" if is_payment else ("estorno" if amount < 0 else "compra"),
    )


# Categorias que o Itaú escreve abaixo de cada compra (formato novo em minúsculas, antigo em
# maiúsculas). A cidade pode vir colada ("lazerOsasco"), então a leitura é por lista conhecida.
BANK_CATEGORIES = (
    "turismo e entretenimento",
    "turismo e entretenim",
    "alimentação",
    "supermercado",
    "restaurante",
    "transporte",
    "veículos",
    "diversos",
    "hobby",
    "serviços",
    "vestuário",
    "educação",
    "viagem",
    "outros",
    "lazer",
    "saúde",
    "eletronicos",
    "eletrônicos",
    "casa",
    "farmácia",
    "pet",
    "beleza",
)
_NAMES = "|".join(re.escape(c).replace(r"\ ", r"\s?") for c in sorted(BANK_CATEGORIES, key=len, reverse=True))
_CATEGORY_NEW = re.compile(rf"^({_NAMES})(?![a-zà-ü])")  # minúsculas, cidade pode vir colada
_CATEGORY_OLD = re.compile(rf"^({_NAMES})\s*(?:\.|$)", re.IGNORECASE)  # "ALIMENTAÇÃO .SAO PAULO"


def _category(segment: str) -> str | None:
    """Linha abaixo do lançamento: "supermercado SAO PAULO", "lazerOsasco" ou "ALIMENTAÇÃO .SAO PAULO"."""
    text = segment.strip()
    match = _CATEGORY_NEW.match(text) or _CATEGORY_OLD.match(text)
    if not match:
        return None
    name = " ".join(match.group(1).lower().split())
    return "turismo e entretenimento" if name.startswith("turismo") else name


def _year(day: int, month: int, reference: date) -> date:
    """A fatura só traz dia/mês: depois do fechamento, a compra é do ano anterior."""
    year = reference.year - 1 if (month, day) > (reference.month, reference.day) else reference.year
    try:
        return date(year, month, day)
    except ValueError:
        return date(year, month, 28)


def _check(statement: Statement, flat: str) -> None:
    printed = _find_money(flat, r"Totaldoslan[çc]amentosatuais" + _MONEY)
    got = statement.spent
    if printed is not None and got != printed:
        statement.problems.append(
            f"{statement.file_name}: soma dos lançamentos lidos (R$ {got}) difere do total impresso (R$ {printed})."
        )
    future_total = sum((t.amount for t in statement.future), Decimal(0))
    if statement.future_installments is not None and statement.future and future_total != statement.next_installments:
        statement.problems.append(
            f"{statement.file_name}: parcelas da próxima fatura lidas (R$ {future_total}) diferem do impresso (R$ {statement.next_installments})."
        )


READER = Reader(
    id="itau",
    name="Itaú",
    detects=is_itau,
    parse=parse_statement,
    meta={
        "bank": "Itaú",
        # como o pagamento desta fatura aparece no extrato da conta
        "payment_in_account": r"PAGAMENTO DE FATURA .*(ITAU|UNICLAS)",
        # nome do banco num boleto/QR (confirmado pelo valor exato da fatura)
        "name_in_account": r"\bITAU\b",
    },
)
