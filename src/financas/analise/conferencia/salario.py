"""Salário pelo extrato (conciliação entre a conta e os holerites): cada depósito de salário na conta, ligado ao holerite que o explica.

O extrato é a fonte principal. Cada "SALÁRIO" que caiu na conta é casado com o holerite de mesmo
líquido (pagamento perto da data). O holerite abre o depósito em partes: salário, hora extra/banco
de horas, 13º, férias, PLR e os descontos (impostos, adiantamento já recebido, consignado...).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.gastos.api import Tag, load_account
from financas.trabalho.api import Payslip, payslip_repository

D = Decimal
WINDOW_DAYS = 45  # depósito e holerite de mesmo líquido, a até 45 dias: é o par
LONG_WINDOW_DAYS = 120  # recibo de férias/folha adiantada sai com data distante: aceita até 4 meses se nada casar antes
NO_DATE_GAP = 999  # holerite sem data impressa: fica atrás de qualquer um com data
PENDING_ADVANCE = "Adiantamento (a folha do mês ainda não saiu)"
KIND_LABEL = {
    "folha": "Folha",
    "adiantamento": "Adiantamento",
    "13": "13º salário",
    "plr": "PLR",
    "ferias": "Férias",
    "outro": "Outro",
}

# (grupo, prefixos da descrição da linha do holerite). A primeira que casar vence.
EARNINGS = (
    (
        "Hora extra e banco de horas",
        ("BANCO DE HORAS", "HORA EXTRA", "HORAS EXTRAS", "ADIC NOTURNO", "DSR PARA ADICIONAL", "ADICIONAL NOTURNO"),
    ),
    ("13º salário", ("1A PARCELA 13", "2A PARCELA 13", "13O SALARIO", "13 SALARIO")),
    ("Férias", ("FERIAS", "1/3", "ABONO", "MEDIAS DE FERIAS", "MÉDIAS DE FÉRIAS")),
    ("PLR", ("PARTICIPACAO NOS LUCROS",)),
    ("Adiantamento", ("PAGAMENTO ADIANTAMENTO",)),
    ("Salário", ("DIAS TRABALHADOS", "DESCANSO SEMANAL", "DIFERENCA SALARIAL", "SALARIO")),
)
DEDUCTIONS = (
    ("Impostos (INSS e IR)", ("I.N.S.S", "INSS", "I.R.R.F", "IRRF")),
    ("Adiantamento já recebido", ("ADIANTAMENTO",)),
    ("Empréstimo consignado", ("EMPRESTIMO", "CONSIGNADO")),
    ("Plano de saúde", ("COPART", "PLANO DE SAUDE", "ASSIST MEDICA")),
)


def _group(description: str, table, fallback: str) -> str:
    text = description.upper()
    for label, prefixes in table:
        if any(text.startswith(p.upper()) for p in prefixes):
            return label
    return fallback


@dataclass
class Deposit:
    day: date
    amount: Decimal
    payslip: Payslip | None = None
    earnings: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    deductions: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))

    @property
    def matched(self) -> bool:
        return self.payslip is not None


@dataclass
class SalaryStatement:
    year: int
    deposits: list[Deposit]
    missing: list[Payslip]  # holerites do ano sem depósito na conta (ainda não caiu, ou caiu em outra conta)
    statement_until: date | None


def compose(p: Payslip, dep: Deposit) -> None:
    for line in p.lines:
        if line.earning:
            dep.earnings[_group(line.description, EARNINGS, "Outros proventos")] += line.earning
        if line.deduction:
            dep.deductions[_group(line.description, DEDUCTIONS, "Outros descontos")] += line.deduction


def build(ctx, year: int) -> SalaryStatement:
    loaded, account = load_account(ctx)
    deposits = []
    if account is not None:
        deposits = [
            Deposit(m.entry.day, m.value) for m in account.moves if m.entry.day.year == year and m.tag is Tag.SALARY
        ]
    docs = [p for p in payslip_repository(ctx).documents() if p.net and p.net > 0]
    used: set[int] = set()
    for dep in sorted(deposits, key=lambda d: d.day):
        best = None
        for i, p in enumerate(docs):
            if i in used or p.net != dep.amount:
                continue
            gap = abs((dep.day - p.paid_on).days) if p.paid_on else NO_DATE_GAP
            if gap <= WINDOW_DAYS and (best is None or gap < best[0]):
                best = (gap, i)
        if best is None:  # mesmo líquido, data impressa fora da janela (acontece em recibo de férias/folha adiantada)
            best = next(
                (
                    (NO_DATE_GAP, i)
                    for i, p in enumerate(docs)
                    if i not in used
                    and p.net == dep.amount
                    and p.paid_on
                    and abs((dep.day - p.paid_on).days) <= LONG_WINDOW_DAYS
                ),
                None,
            )
        if best:
            used.add(best[1])
            dep.payslip = docs[best[1]]
            compose(dep.payslip, dep)
    until = max((s.end for s in loaded.statements), default=None) if loaded.statements else None
    missing = [p for i, p in enumerate(docs) if i not in used and p.paid_on and p.paid_on.year == year]
    return SalaryStatement(year, sorted(deposits, key=lambda d: d.day), sorted(missing, key=lambda p: p.paid_on), until)


def _restated(p: Payslip, description: str) -> bool:
    """Linha que repete dinheiro já pago em outro recibo: o adiantamento, e as férias que a folha seguinte reapresenta."""
    text = description.upper()
    if text.startswith(("PAGAMENTO ADIANTAMENTO", "ADIANTAMENTO")):
        return True
    return p.kind.value == "folha" and any(k in text for k in ("FERIA", "FÉRIA", "1/3", "ABONO"))


def annual(stmt: SalaryStatement) -> tuple[dict[str, Decimal], dict[str, Decimal]]:
    """O ano em partes, sem contar duas vezes: proventos - descontos = soma dos depósitos."""
    earnings: dict[str, Decimal] = defaultdict(Decimal)
    deductions: dict[str, Decimal] = defaultdict(Decimal)
    folhas = {d.payslip.competence for d in stmt.deposits if d.payslip and d.payslip.kind.value == "folha"}
    for dep in stmt.deposits:
        p = dep.payslip
        if p is None:
            earnings["Sem holerite"] += dep.amount
            continue
        if p.kind.value == "adiantamento" and p.competence not in folhas:
            earnings[PENDING_ADVANCE] += dep.amount  # a folha que desconta este adiantamento ainda não saiu
            continue
        for line in p.lines:
            if _restated(p, line.description):
                continue
            if line.earning:
                earnings[_group(line.description, EARNINGS, "Outros proventos")] += line.earning
            if line.deduction:
                deductions[_group(line.description, DEDUCTIONS, "Outros descontos")] += line.deduction
    return dict(earnings), dict(deductions)


def normal_salary(ctx, year: int) -> tuple[Decimal, str] | None:
    """Salário de um mês normal: o mês mais recente com adiantamento + folha e sem hora extra, 13º, férias ou PLR."""
    by: dict[str, list] = defaultdict(list)
    for d in build(ctx, year).deposits:
        if d.payslip:
            by[d.payslip.competence].append(d)
    for competence in sorted(by, reverse=True):
        deposits = by[competence]
        kinds = {d.payslip.kind.value for d in deposits}
        groups = {g for d in deposits for g in d.earnings}
        if kinds == {"adiantamento", "folha"} and groups <= {"Adiantamento", "Salário"}:
            return sum((d.amount for d in deposits), Decimal(0)), competence
    return None
