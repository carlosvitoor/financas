"""Dados do salário para a tela "Monte sua visão": holerites e quanto você ganha por hora trabalhada."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from financas.core.datasets import DATE, HOURS, MONEY, MONTH, NUMBER, TEXT, Dataset, DatasetSpec, Field
from financas.core.errors import AppError
from financas.modules.banco_horas.api import bank_hours_service
from financas.modules.salario.domain import BANK_PREFIXES, cash_day, sum_lines
from financas.payslips import Payslip, PayslipKind

D = Decimal
KIND_LABELS = {
    PayslipKind.FOLHA: "Folha",
    PayslipKind.ADIANTAMENTO: "Adiantamento",
    PayslipKind.DECIMO_TERCEIRO: "13º salário",
    PayslipKind.PLR: "PLR",
    PayslipKind.FERIAS: "Férias",
    PayslipKind.OUTRO: "Outros",
}


def _gross(p: Payslip) -> Decimal:
    return p.gross_total if p.gross_total is not None else sum((line.earning for line in p.lines), D(0))


def _deductions(p: Payslip) -> Decimal:
    return p.deduction_total if p.deduction_total is not None else sum((line.deduction for line in p.lines), D(0))


def _taxes(p: Payslip) -> Decimal:
    """INSS e IR do recibo (inclusive os de férias)."""
    return sum_lines(p.lines, "deduction", contains=("INSS", "I.N.S.S", "IRRF", "I.R.R.F"))


def _payslips(ctx) -> list[Payslip]:
    return ctx.payslips.all()[0]


def _load_payslips(ctx, today: date) -> Dataset:
    december = ctx.settings.payroll.december_payday
    rows = []
    for p in _payslips(ctx):
        rows.append(
            {
                "competencia": p.competence,
                "pago_em": cash_day(p, ctx.calendar, december),
                "tipo": KIND_LABELS[p.kind],
                "bruto": _gross(p),
                "descontos": _deductions(p),
                "liquido": p.net,
                "salario_base": p.base_salary,
                "inss": sum_lines(p.lines, "deduction", contains=("INSS", "I.N.S.S")),
                "ir": sum_lines(p.lines, "deduction", contains=("IRRF", "I.R.R.F")),
                "banco": sum_lines(p.lines, "earning", prefixes=BANK_PREFIXES),
                "fgts": p.fgts,
            }
        )
    fields = [
        Field("competencia", "Competência", MONTH),
        Field("pago_em", "Dia do pagamento", DATE),
        Field("tipo", "Tipo de holerite", TEXT),
        Field("bruto", "Bruto (proventos)", MONEY),
        Field("descontos", "Descontos", MONEY),
        Field("liquido", "Líquido", MONEY),
        Field("salario_base", "Salário base", MONEY),
        Field("inss", "INSS", MONEY),
        Field("ir", "Imposto de renda", MONEY),
        Field("banco", "Banco de horas pago (bruto, com DSR)", MONEY),
        Field("fgts", "FGTS depositado", MONEY),
    ]
    notes = ["Na folha, o líquido já vem sem o adiantamento: some Folha + Adiantamento para o salário líquido do mês."]
    return Dataset(fields, rows, notes)


def _load_hourly(ctx, today: date) -> Dataset:
    """Um mês por linha: horas do ponto ao lado do que os holerites daquele mês pagaram."""
    hours: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(D))
    warnings: list[str] = []
    try:
        for d in bank_hours_service(ctx, projection=False).all_days():
            m = hours[f"{d.day:%Y-%m}"]
            m["trabalhadas"] += D(d.worked_minutes) / 60
            m["extras"] += max(d.credit, D(0)) / 60
            m["dias"] += 1 if d.punches else 0
    except AppError as error:
        warnings.append(f"Ponto fora da conta: {error.message}")
    pay: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(D))
    divisor = ctx.settings.payroll.hours_divisor
    for p in _payslips(ctx):
        m = pay[p.competence]
        if p.kind is PayslipKind.FOLHA:
            # líquido do trabalho: o que sobra do bruto depois dos impostos. Adiantamento, empréstimo
            # consignado e benefícios descontados na folha não mudam quanto a hora vale.
            m["bruto"] += _gross(p)
            m["liquido"] += _gross(p) - _taxes(p)
            m["banco"] += sum_lines(p.lines, "earning", prefixes=BANK_PREFIXES)
            if p.base_salary:
                m["hora_contratada"] = p.base_salary / divisor
        elif p.kind is not PayslipKind.ADIANTAMENTO:  # o adiantamento já está dentro do bruto da folha
            m["outros"] += p.net
    rows = []
    for month in sorted(set(hours) | set(pay)):
        h, p = hours.get(month, {}), pay.get(month, {})
        worked = h.get("trabalhadas", D(0))
        rows.append(
            {
                "mes": month,
                "trabalhadas": worked,
                "extras": h.get("extras", D(0)),
                "dias": h.get("dias", D(0)),
                "bruto": p.get("bruto"),
                "liquido": p.get("liquido"),
                "banco": p.get("banco"),
                "outros": p.get("outros", D(0)) if p else None,
                "hora_contratada": p.get("hora_contratada"),
                "por_hora_bruto": p["bruto"] / worked if worked and p.get("bruto") else None,
                "por_hora_liquido": p["liquido"] / worked if worked and p.get("liquido") else None,
            }
        )
    fields = [
        Field("mes", "Mês", MONTH),
        Field("trabalhadas", "Horas trabalhadas", HOURS, "do espelho de ponto"),
        Field("extras", "Horas extras", HOURS, "o que somou ao banco no mês"),
        Field("dias", "Dias com batida", NUMBER),
        Field("bruto", "Salário bruto do mês", MONEY, "proventos da folha"),
        Field("liquido", "Salário líquido do mês", MONEY, "bruto da folha − INSS − IR"),
        Field("banco", "Banco de horas pago no mês (bruto)", MONEY),
        Field("outros", "13º, férias e PLR (líquido)", MONEY),
        Field("hora_contratada", "Hora contratada (bruto)", MONEY, f"salário base ÷ {divisor}h"),
        Field("por_hora_bruto", "Ganho por hora trabalhada (bruto)", MONEY, "bruto ÷ horas trabalhadas"),
        Field("por_hora_liquido", "Ganho por hora trabalhada (líquido)", MONEY, "líquido ÷ horas trabalhadas"),
    ]
    notes = [
        "Ganho por hora = o que o holerite do mês pagou ÷ as horas que você bateu no ponto naquele mês.",
        "Líquido aqui = bruto da folha − INSS − IR. Adiantamento e empréstimo consignado não entram: não mudam quanto a sua hora vale.",
        "Mês sem holerite ainda (o atual) fica fora da razão: só contam meses com horas e pagamento.",
        'Para vários meses juntos, use a métrica "Razão" (soma do salário ÷ soma das horas), não a média das razões.',
        "O banco de horas é pago meses depois de trabalhado: num mês de pagamento do banco o ganho por hora sobe.",
    ]
    return Dataset(fields, rows, notes, warnings)


DATASETS = (
    DatasetSpec(
        "ganho-hora",
        "Ganho por hora (mês a mês)",
        "Cada linha é um mês: horas do ponto e o que os holerites pagaram.",
        _load_hourly,
    ),
    DatasetSpec(
        "holerites", "Holerites", "Cada linha é um holerite (folha, adiantamento, 13º, férias, PLR).", _load_payslips
    ),
)
