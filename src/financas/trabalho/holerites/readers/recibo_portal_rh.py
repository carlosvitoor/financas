"""Holerite no layout "recibo do portal de RH". O texto vira modelo em `parse_payslip_text` (função pura)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal
from pathlib import Path

from financas.core.readers import Reader
from financas.trabalho.holerites.models import Payslip, PayslipKind, PayslipLine, VacationInfo

# quadro de incidências: salário base, base INSS, base FGTS, FGTS do mês, base IRRF, faixa IRRF
FGTS_BASE_COLUMN, FGTS_COLUMN = 2, 3

# Código, descrição, referência e um ou dois valores (alguns recibos omitem a coluna zerada).
_LINE = re.compile(r"^(\d{4})\s+(.+?)\s+([\d.,]+)\s+R\$\s*([\d.,]+)(?:\s+R\$\s*([\d.,]+))?\s*$")
_COMPETENCE = re.compile(r"Compet[êe]ncia:\s*(\d{2})/(\d{4})")
_BASE_SALARY = re.compile(r"Sal[áa]rio Base[^\n]*\n\s*R\$\s*([\d.,]+)")
_BRACKET = re.compile(r"Faixa IRRF[^\n]*\n([^\n]*)")
_PAID_ON = re.compile(r"DATA DO PAGAMENTO:\s*(\d{2})/(\d{2})/(\d{4})")
_TOTALS = re.compile(r"Total de Descontos\s*\n\s*R\$\s*([\d.,]+)\s+R\$\s*([\d.,]+)")
_NET = re.compile(r"L[íi]quido\s+R\$\s*([\d.,]+)")
# Incidências: Salário Base | Sal.Contr.INSS | B.Calc.FGTS | FGTS do Mês | Base Calc.IRRF | Faixa IRRF
_FGTS = re.compile(r"FGTS do M[êe]s[^\n]*\n([^\n]*)")
_DATE = r"(\d{2}/\d{2}/\d{4})"
_LEAVE = re.compile(rf"GOZO F[ÉE]RIAS:\s*{_DATE}\s*a\s*{_DATE}", re.I)
_ACCRUAL = re.compile(rf"PER[ÍI]ODO AQUISITIVO:\s*{_DATE}\s*a\s*{_DATE}", re.I)

# Quando o recibo traz um valor só, decide se é desconto pela descrição.
_DEDUCTION_HINTS = ("INSS", "I.N.S.S", "IRRF", "I.R.R.F", "DESC", "CONTRIBUICAO", "COPART", "EMPRESTIMO", "PENSAO")

# Ordem importa: o título do 13º também contém "SALARIO".
_KINDS = (
    ("ADIANTAMENTO QUINZENAL", PayslipKind.ADIANTAMENTO),
    ("13", PayslipKind.DECIMO_TERCEIRO),
    ("PARTICIPACAO DOS LUCROS", PayslipKind.PLR),
    ("RECIBO DE FERIAS", PayslipKind.FERIAS),
    ("PAGAMENTO DE SALARIO", PayslipKind.FOLHA),
)


def parse_br_number(text: str) -> Decimal:
    """Aceita "1.234,56" (pt-BR) e "27.50" (ponto decimal)."""
    text = text.replace("R$", "").strip()
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    return Decimal(text)


def parse_payslip_text(text: str) -> Payslip | None:
    """Interpreta o texto de um holerite. Devolve None se não parecer um holerite."""
    kind = _kind(text)
    competence = _COMPETENCE.search(text)
    paid = _PAID_ON.search(text)
    paid_on = date(int(paid.group(3)), int(paid.group(2)), int(paid.group(1))) if paid else None
    if competence:
        month = f"{competence.group(2)}-{competence.group(1)}"
    elif kind is PayslipKind.FERIAS and paid_on:
        month = f"{paid_on.year}-{paid_on.month:02d}"  # o recibo de férias não traz competência
    else:
        return None
    salary = _BASE_SALARY.search(text) or re.search(r"SAL[ÁA]RIO BASE:\s*R\$\s*([\d.,]+)", text)
    totals = _TOTALS.search(text)
    net = _NET.search(text)
    fgts = _FGTS.search(text)
    incidences = re.findall(r"R\$\s*([\d.,]+)", fgts.group(1)) if fgts else []
    return Payslip(
        competence=month,
        paid_on=paid_on,
        lines=tuple(_parse_lines(text)),
        base_salary=parse_br_number(salary.group(1)) if salary else None,
        ir_bracket_pct=_parse_bracket(text),
        kind=kind or PayslipKind.FOLHA,
        gross_total=parse_br_number(totals.group(1)) if totals else None,
        deduction_total=parse_br_number(totals.group(2)) if totals else None,
        net_total=parse_br_number(net.group(1)) if net else None,
        vacation=_vacation(text) if kind is PayslipKind.FERIAS else None,
        fgts_base=parse_br_number(incidences[FGTS_BASE_COLUMN]) if len(incidences) > FGTS_COLUMN else None,
        fgts=parse_br_number(incidences[FGTS_COLUMN]) if len(incidences) > FGTS_COLUMN else None,
    )


def parse_payslip_pdf(path: Path) -> Payslip | None:
    try:
        from pypdf import PdfReader  # noqa: PLC0415 - biblioteca pesada: só carrega quando há arquivo para ler
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        raise RuntimeError("Instale o pypdf para ler holerites (pip install pypdf).") from exc
    pages = PdfReader(str(path)).pages
    return parse_payslip_text(pages[0].extract_text() or "") if pages else None


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()


def _kind(text: str) -> PayslipKind | None:
    title = _plain(text.strip().splitlines()[0]) if text.strip() else ""
    title = title.split("COMPETENCIA")[0]  # o ano da competência não pode virar "13"
    return next((kind for marker, kind in _KINDS if marker in title), None)


def _parse_lines(text: str):
    for raw in text.splitlines():
        match = _LINE.match(raw.strip())
        if not match:
            continue
        code, description, reference, first, second = match.groups()
        description = description.strip()
        if second is not None:
            earning, deduction = parse_br_number(first), parse_br_number(second)
        elif any(hint in _plain(description) for hint in _DEDUCTION_HINTS):
            earning, deduction = Decimal(0), parse_br_number(first)
        else:
            earning, deduction = parse_br_number(first), Decimal(0)
        yield PayslipLine(code, description, parse_br_number(reference), earning, deduction)


def _parse_bracket(text: str) -> Decimal | None:
    match = _BRACKET.search(text)
    if not match:
        return None
    values = re.findall(r"R\$\s*([\d.,]+)", match.group(1))
    return parse_br_number(values[-1]) if values else None


def _to_date(text: str) -> date:
    day, month, year = (int(p) for p in text.split("/"))
    return date(year, month, day)


def _vacation(text: str) -> VacationInfo:
    leave, accrual = _LEAVE.search(text), _ACCRUAL.search(text)
    return VacationInfo(
        leave_start=_to_date(leave.group(1)) if leave else None,
        leave_end=_to_date(leave.group(2)) if leave else None,
        accrual_start=_to_date(accrual.group(1)) if accrual else None,
        accrual_end=_to_date(accrual.group(2)) if accrual else None,
    )


def detects(text: str) -> bool:
    return "Total de Descontos" in text and "DATA DO PAGAMENTO" in text


READER = Reader(id="recibo_portal_rh", name="Recibo do portal de RH", detects=detects, parse=parse_payslip_pdf)
