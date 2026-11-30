from __future__ import annotations

from decimal import Decimal

from financas.core.flows import ENTRADA, SAIDA
from financas.modules.fluxo.schemas import (
    BalanceOut,
    BestWorstOut,
    CategoryOut,
    CheckMonthOut,
    CheckOut,
    FluxoOut,
    InsightOut,
    KpisOut,
    MonthOut,
    ReasonOut,
    SourceOut,
)
from financas.modules.fluxo.service import FlowReport

D = Decimal
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _f(value: Decimal) -> float:
    return float(round(value, 2))


def _br(value: Decimal) -> str:
    return "R$ " + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _name(month: str) -> str:
    return MONTHS[int(month[5:]) - 1]


def present_flow(report: FlowReport) -> FluxoOut:
    entradas_ids, saidas_ids = report.ids(ENTRADA), report.ids(SAIDA)
    months_out, running = [], D(0)
    rows = []
    for m in report.months:
        entradas, saidas = m.total(entradas_ids), m.total(saidas_ids)
        saldo = entradas - saidas
        running += saldo
        rows.append((m, entradas, saidas, saldo))
        months_out.append(
            MonthOut(
                month=m.month,
                entradas=_f(entradas),
                saidas=_f(saidas),
                entradas_projected=_f(m.total(entradas_ids, projected=True)),
                saidas_projected=_f(m.total(saidas_ids, projected=True)),
                saldo=_f(saldo),
                acumulado=_f(running),
                by_source={s: _f(m.actual.get(s, D(0)) + m.projected.get(s, D(0))) for s in entradas_ids | saidas_ids},
                projected_by_source={
                    s: _f(m.projected.get(s, D(0))) for s in entradas_ids | saidas_ids if m.projected.get(s)
                },
            )
        )

    total_in = sum((r[1] for r in rows), D(0))
    total_out = sum((r[2] for r in rows), D(0))
    active = [r for r in rows if r[1] or r[2]]
    # meses com as duas pontas (para não chamar de "melhor mês" um mês sem fatura)
    both = [r for r in active if r[1] and r[2]]
    best = max(both, key=lambda r: r[3], default=None)
    worst = min(both, key=lambda r: r[3], default=None)
    negative = [r for r in both if r[3] < 0]

    sources = []
    for s in report.flow.sources:
        actual = sum((m.actual.get(s.id, D(0)) for m in report.months), D(0))
        projected = sum((m.projected.get(s.id, D(0)) for m in report.months), D(0))
        sources.append(
            SourceOut(
                id=s.id, label=s.label, direction=s.direction, href=s.href, actual=_f(actual), projected=_f(projected)
            )
        )

    def categories(direction: str) -> list[CategoryOut]:
        items = sorted(report.categories[direction].items(), key=lambda kv: kv[1], reverse=True)
        return [
            CategoryOut(
                id=k, label=report.category_labels.get(k, k), value=_f(v), group=report.category_groups.get(k, "")
            )
            for k, v in items
            if v
        ]

    return FluxoOut(
        year=report.year,
        years=sorted(report.flow.years | {report.today.year}),
        today=report.today,
        kpis=KpisOut(
            entradas=_f(total_in),
            saidas=_f(total_out),
            saldo=_f(total_in - total_out),
            savings_pct=float(round((total_in - total_out) / total_in * 100, 1)) if total_in > 0 else None,
            negative_months=len(negative),
            best=BestWorstOut(month=best[0].month, saldo=_f(best[3])) if best else None,
            worst=BestWorstOut(month=worst[0].month, saldo=_f(worst[3])) if worst else None,
        ),
        sources=sources,
        months=months_out,
        entrada_categories=categories(ENTRADA),
        saida_categories=categories(SAIDA),
        insights=[
            InsightOut(tone=t, title=a, detail=b) for t, a, b in _insights(report, rows, total_in, total_out, negative)
        ],
        cash_months=sorted(m.month for m in report.months if m.cash),
        balance=_balance(report, entradas_ids, saidas_ids),
        checks=[_check(c) for c in report.checks],
        notes=report.flow.notes,
        warnings=report.flow.warnings,
    )


def _insights(report: FlowReport, rows, total_in: Decimal, total_out: Decimal, negative) -> list[tuple[str, str, str]]:
    out = []
    saidas_labels = [s.label for s in report.flow.sources if s.direction == SAIDA]
    if total_in > 0 and total_out > 0:
        rate = (total_in - total_out) / total_in
        pct = f"{rate * 100:.0f}%"
        if rate >= D("0.2"):
            out.append(
                (
                    "ok",
                    f"Sobrou {pct} do que entrou",
                    f"{_br(total_in - total_out)} de {_br(total_in)} em {report.year}, contando só as saídas já ligadas.",
                )
            )
        elif rate >= 0:
            out.append(
                (
                    "info",
                    f"Sobrou {pct} do que entrou",
                    f"{_br(total_in - total_out)} de {_br(total_in)}. Uma meta comum é guardar 20%.",
                )
            )
        else:
            out.append(("warn", "Saiu mais do que entrou no ano", f"{_br(total_out - total_in)} acima das entradas."))
    if negative:
        names = ", ".join(_name(r[0].month) for r in negative)
        out.append(
            ("warn", f"{len(negative)} mês(es) no vermelho: {names}", "Meses em que as saídas passaram das entradas.")
        )
    saidas = sorted(
        ((k, v) for k, v in report.categories[SAIDA].items() if k != "sem_categoria"),  # "sem categoria" não diz nada
        key=lambda kv: kv[1],
        reverse=True,
    )
    if saidas and total_out > 0:
        key, value = saidas[0]
        label = report.category_labels.get(key, key)
        out.append(
            ("info", f"Maior saída: {label}", f"{_br(value)} no ano, {value / total_out * 100:.0f}% das saídas.")
        )
    actual_out = [(m.month, m.total(report.ids(SAIDA), projected=False)) for m, *_ in rows]
    first = [v for month, v in actual_out if int(month[5:]) <= 6 and v]
    second = [v for month, v in actual_out if int(month[5:]) > 6 and v]
    if first and second:
        a, b = sum(first, D(0)) / len(first), sum(second, D(0)) / len(second)
        if a > 0 and b > a * D("1.2"):
            out.append(
                (
                    "warn",
                    f"Saídas {((b - a) / a * 100):.0f}% maiores no 2º semestre",
                    f"Média de {_br(b)}/mês contra {_br(a)}/mês no 1º semestre.",
                )
            )
    if saidas_labels:
        out.append(
            (
                "info",
                "Saídas incluídas: " + ", ".join(saidas_labels),
                'Cada fonte nova de saída aparece aqui sozinha. Veja em "Como cada fonte é contada" o que fica de fora para não contar duas vezes.',
            )
        )
    return out


# ---- conferência com o extrato ------------------------------------------------------------

COMPARED = {
    "salario": ("holerites (líquido de cada recibo)", "Salário que caiu na conta x líquido dos holerites, mês a mês."),
    "mercado_livre": (
        "planilha do Mercado Livre (lucro)",
        "O extrato mostra o dinheiro que você mandou para a conta; a planilha, o lucro das vendas. Não precisam ser iguais.",
    ),
}
CARD_NOTE = (
    "faturas (compras, no mês do vencimento)",
    "Pago pela conta x compras das faturas. Pagamento antecipado, parcial ou da fatura de dez/2025 cai em outro mês; o total do período fica perto.",
)


def _check(c) -> CheckOut:
    compared, note = COMPARED.get(c.source.id, CARD_NOTE if c.source.id.startswith("cartao-") else ("a fonte", ""))
    diff = c.by_statement - c.by_source
    return CheckOut(
        id=c.source.id,
        label=c.source.label,
        direction=c.source.direction,
        compared_with=compared,
        by_statement=_f(c.by_statement),
        by_source=_f(c.by_source),
        difference=_f(diff),
        ok=abs(diff) < D("0.01"),
        note=note,
        months=[CheckMonthOut(month=m, statement=_f(a), source=_f(b)) for m, (a, b) in c.months.items()],
    )


def _balance(report: FlowReport, entradas_ids: set[str], saidas_ids: set[str]) -> BalanceOut | None:
    b = report.flow.balance
    if b is None:
        return None
    cash = [m for m in report.months if m.cash]
    entradas = sum((m.total(entradas_ids, projected=False) for m in cash), D(0))
    saidas = sum((m.total(saidas_ids, projected=False) for m in cash), D(0))
    outside = sum(b.outside.values(), D(0))
    expected = b.opening + entradas - saidas + outside
    return BalanceOut(
        opening=_f(b.opening),
        opening_day=b.opening_day,
        entradas=_f(entradas),
        saidas=_f(saidas),
        outside=_f(outside),
        expected=_f(expected),
        closing=_f(b.closing),
        closing_day=b.closing_day,
        ok=abs(expected - b.closing) < D("0.01"),
        reasons=[
            ReasonOut(reason=r, value=_f(v)) for r, v in sorted(b.outside_reasons.items(), key=lambda kv: -abs(kv[1]))
        ],
    )
