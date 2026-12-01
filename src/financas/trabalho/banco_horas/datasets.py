"""Dados do ponto para a tela "Monte sua visão": um dia por linha, de todos os ciclos já processados."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from financas.core.datasets import BOOL, DATE, HOURS, MONEY, TEXT, Dataset, DatasetSpec, Field
from financas.core.errors import AppError
from financas.trabalho.banco_horas.router import RULES, build_service
from financas.trabalho.holerites.api import payroll_profiles

KINDS = {"workday": "Dia útil", "saturday": "Sábado", "sunday": "Domingo", "holiday": "Feriado"}
H = Decimal(60)


def _hours(minutes) -> Decimal:
    return Decimal(minutes) / H


def _load(ctx, _today: date) -> Dataset:
    service = build_service(ctx, projection=False)
    days = service.all_days()
    notes = [
        "Horas no banco: o que o dia soma ou tira do banco (domingo e feriado valem +40%; dia útil conta o que passou de 8h).",
        "Valor das horas no banco: estimado a +75% e com DSR, como o banco paga até 120h. Acima disso a empresa paga +100%.",
    ]
    rate = dsr = net = None
    warnings: list[str] = []
    try:
        profile = payroll_profiles(ctx).current()
        rate, dsr, net = profile.hourly_rate, profile.dsr_ratio, profile.net_ratio
    except AppError as error:
        warnings.append(f"Sem valor da hora: {error.message}")
    first_tier = RULES.payout_tiers[0].rate
    rows = []
    for d in days:
        credit = _hours(d.credit)
        bank_gross = credit * rate * first_tier * (1 + dsr) if rate is not None else None
        rows.append(
            {
                "data": d.day,
                "tipo": KINDS[d.kind],
                "batida": bool(d.punches),
                "entrada": _hours(d.punches[0]) if d.punches else None,
                "saida": _hours(d.punches[-1]) if d.punches else None,
                "trabalhadas": _hours(d.worked_minutes),
                "banco": credit,
                "extras": max(credit, Decimal(0)),
                "valor_banco": bank_gross,
                "valor_banco_liquido": bank_gross * net if bank_gross is not None else None,
            }
        )
    fields = [
        Field("data", "Dia", DATE),
        Field("tipo", "Tipo de dia", TEXT),
        Field("batida", "Teve batida", BOOL),
        Field("entrada", "Horário de entrada", HOURS, "primeira batida do dia"),
        Field("saida", "Horário de saída", HOURS, "última batida do dia"),
        Field("trabalhadas", "Horas trabalhadas", HOURS),
        Field("banco", "Horas no banco", HOURS, "pode ser negativo"),
        Field("extras", "Horas extras", HOURS, "só o que somou ao banco"),
        Field("valor_banco", "Valor das horas no banco (bruto)", MONEY, "estimado a +75% com DSR"),
        Field("valor_banco_liquido", "Valor das horas no banco (líquido)", MONEY, "estimado na faixa de IR"),
    ]
    return Dataset(fields, rows, notes, warnings)


DATASETS = (DatasetSpec("ponto", "Ponto (dia a dia)", "Cada linha é um dia do espelho de ponto.", _load),)
