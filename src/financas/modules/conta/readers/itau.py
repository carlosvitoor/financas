"""Leitor do extrato de conta corrente Itaú (PDF "Extrato conta corrente" do app/internet banking).

O extrato tem colunas fixas (Data | Lançamentos | Descrição | Valor | Saldo), com o mais recente
primeiro. Linhas só com data e saldo são o saldo do fim daquele dia: servem para conferir a
leitura (saldo anterior + lançamentos do dia = saldo do dia), centavo a centavo.
Tipo e descrição podem continuar na linha de baixo ("PAGAMENTO DE PIX QR" / "CODE").
A parte "Lançamentos futuros" (agendados) é ignorada.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from financas.core.readers import Reader
from financas.modules.conta.models import AccountStatement, Entry

DATE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
MONEY = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d{2}$")
PERIOD = re.compile(r"Período de visualização:\s*(\d{2}/\d{2}/\d{4})\s*até\s*(\d{2}/\d{2}/\d{4})")
ISSUED = re.compile(r"Emitido em:\s*(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2}:\d{2})")
FUTURE = re.compile(r"^(\d{2}/\d{2}/\d{4}) (.+?) (-?\d{1,3}(?:\.\d{3})*,\d{2})$")
ACCOUNT = re.compile(r"agência:\s*(\d+)\s*conta:\s*([\d-]+)")
LINE_GAP = 22  # pt: continuação de um lançamento fica logo abaixo dele


def is_itau_account(text: str) -> bool:
    return "Extrato conta corrente" in text and "Período de visualização" in text


def _day(text: str) -> date:
    return datetime.strptime(text, "%d/%m/%Y").date()


def _money(text: str) -> Decimal:
    return Decimal(text.replace(".", "").replace(",", "."))


@dataclass
class _Row:
    day: date
    top: float
    kind: list[str] = field(default_factory=list)
    description: list[str] = field(default_factory=list)
    amount: Decimal | None = None
    balance: Decimal | None = None


def _lines(page) -> list[list[dict]]:
    words = sorted(page.extract_words(), key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[list[dict]] = []
    for w in words:
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= 2.5:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def read_pdf(path: Path) -> tuple[str, list[_Row], list[tuple[date, str, Decimal]]]:
    """Texto do cabeçalho, linhas da seção "Lançamentos" (na ordem do PDF) e os lançamentos futuros anunciados."""
    import pdfplumber

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    rows: list[_Row] = []
    header_text: list[str] = []
    future: list[tuple[date, str, Decimal]] = []
    section = "antes"  # antes -> futuros -> lancamentos -> fim
    cols: dict[str, float] | None = None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for line in _lines(page):
                text = " ".join(w["text"] for w in line)
                if section == "fim":
                    break
                if section in ("antes", "futuros"):
                    header_text.append(text)
                if text.startswith("Data Lançamentos Descrição"):
                    cols = {
                        "kind": line[1]["x0"] - 2,
                        "desc": next(w["x0"] for w in line if w["text"].startswith("Descri")) - 2,
                        "saldo": next(w["x0"] for w in line if w["text"] == "Saldo") - 8,
                    }
                    continue
                if text.startswith("Lançamentos futuros"):
                    section = "futuros"
                    continue
                if text == "Lançamentos":
                    section = "lancamentos"
                    continue
                if text.startswith("Posição consolidada"):
                    section = "fim"
                    continue
                if section == "futuros":  # ex.: "30/11/2026 SALÁRIO REMUNERACAO/SALARIO 2.604,24"
                    m = FUTURE.match(text)
                    if m:
                        future.append((_day(m.group(1)), m.group(2).strip(), _money(m.group(3))))
                    continue
                if section != "lancamentos" or cols is None:
                    continue
                first = line[0]["text"]
                if DATE.match(first):
                    row = _Row(_day(first), line[0]["top"])
                    rows.append(row)
                    rest = line[1:]
                elif rows and 0 < line[0]["top"] - rows[-1].top <= LINE_GAP and line[0]["x0"] >= cols["kind"]:
                    row = rows[-1]  # continuação do lançamento de cima
                    row.top = line[0]["top"]
                    rest = line
                else:
                    continue
                for w in rest:
                    t = w["text"]
                    if MONEY.match(t) and w["x1"] > cols["desc"] + 120:
                        if w["x0"] >= cols["saldo"]:
                            row.balance = _money(t)
                        else:
                            row.amount = _money(t)
                    elif w["x0"] < cols["desc"]:
                        row.kind.append(t)
                    else:
                        row.description.append(t)
            if section == "fim":
                break
    return "\n".join(header_text), rows, future


def _clean(kind: str, description: str) -> str:
    """Tira a repetição do tipo que o Itaú põe na descrição quando não informa o nome."""
    if description.replace(" CODE", "").strip() in (kind, kind.replace(" CODE", "")):
        return ""
    return re.sub(r"^PAG BOLETO\s+", "", description).strip()


def parse_statement(path: Path) -> AccountStatement:
    header, rows, future = read_pdf(path)
    if not is_itau_account(header):
        raise ValueError("não é um extrato de conta corrente Itaú")
    period = PERIOD.search(header)
    start, end = _day(period.group(1)), _day(period.group(2))
    issued_m = ISSUED.search(header)
    issued = datetime.strptime(" ".join(issued_m.groups()), "%d/%m/%Y %H:%M:%S") if issued_m else None
    acc = ACCOUNT.search(header)
    holder = header.splitlines()[0].strip() if header else ""
    statement = AccountStatement(
        bank="Itaú",
        holder=holder,
        account=f"{acc.group(1)}/{acc.group(2)}" if acc else "",
        start=start,
        end=end,
        issued=issued,
        opening=None,
        closing=None,
        file_name=path.name,
    )
    statement.future = [Entry(day, "FUTURO", text, amount) for day, text, amount in future]

    # do mais antigo para o mais recente (o PDF vem do mais recente para o mais antigo)
    if rows and rows[0].day >= rows[-1].day:
        rows = rows[::-1]
    running: Decimal | None = None
    pending = Decimal(0)  # lançamentos antes do primeiro saldo
    for row in rows:
        if row.amount is not None:
            kind = " ".join(row.kind)
            statement.entries.append(Entry(row.day, kind, _clean(kind, " ".join(row.description)), row.amount))
            if running is None:
                pending += row.amount
            else:
                running += row.amount
        if row.balance is not None and row.amount is None:
            if running is None:
                running = row.balance
                statement.opening = row.balance - pending if row.day >= start else row.balance
                if pending and row.day < start:
                    statement.problems.append(
                        f"{path.name}: há lançamentos antes do saldo inicial; não deu para conferir."
                    )
            elif running == -row.balance:
                pass  # o PDF não imprime o sinal do saldo negativo (conta no limite)
            elif running != row.balance:
                statement.problems.append(
                    f"{path.name}: o saldo de {row.day:%d/%m/%Y} no extrato é {row.balance} e a soma dos lançamentos dá {running}. "
                    "Algum lançamento pode ter sido lido errado."
                )
                running = row.balance
    statement.closing = running
    if not statement.entries and not rows:
        statement.problems.append(f"{path.name}: nenhum lançamento encontrado.")
    return statement


READER = Reader(id="itau", name="Itaú", detects=is_itau_account, parse=parse_statement, meta={"bank": "Itaú"})
