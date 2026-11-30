"""Caso de uso: extratos + suas regras -> painel da conta."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal

from financas.core.categorias import Taxonomy
from financas.modules.cartoes.api import CategoryStore
from financas.modules.conta.analysis import Account, analyze, card_bills, card_folders
from financas.modules.conta.classify import ENTRADA, IGNORE, PEOPLE, SAIDA, UNCATEGORIZED, Movement, Tag
from financas.modules.conta.groups import totals as group_totals
from financas.modules.conta.repository import AccountRepository
from financas.modules.conta.schemas import (
    CategoryOut,
    CategoryRowOut,
    CounterpartOut,
    GroupRowOut,
    IgnoredOut,
    InsightOut,
    MonthDetailOut,
    MonthOut,
    MovementOut,
    PendingOut,
    RecurringOut,
    StatementOut,
    SummaryOut,
    TopOut,
)
from financas.modules.conta.store import RuleStore

D = Decimal


def _f(value: Decimal | None) -> float | None:
    return float(round(value, 2)) if value is not None else None


def _brl(value: Decimal) -> str:
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {text}"


class ContaService:
    def __init__(
        self,
        repository: AccountRepository,
        rules: RuleStore,
        card_categories: CategoryStore,
        today: date,
        cartoes_root=None,
        card_cache=None,
        tax: Taxonomy | None = None,
    ) -> None:
        self._tax = tax or Taxonomy.load()
        self._cards = card_folders(cartoes_root) if cartoes_root is not None else ()
        self._bills = (
            card_bills(cartoes_root, card_cache) if cartoes_root is not None and card_cache is not None else ()
        )
        self._repository = repository
        self._rules = rules
        self._card_categories = card_categories
        self._today = today

    def set_rule(self, key: str, direction: str, category: str | None) -> str:
        if direction not in (ENTRADA, SAIDA):
            raise ValueError("direção inválida")
        name = " ".join((category or "").split())
        self._rules.save(direction, key, name or None)
        return name

    def add_statement(self, content: bytes):
        return self._repository.add(content)

    def summary(self, year: int | None = None, month: str | None = None) -> SummaryOut:
        loaded = self._repository.load()
        account = analyze(loaded, self._rules.load(), self._cards, self._bills, self._tax)
        years = sorted({m.entry.day.year for m in account.moves}) or [self._today.year]
        year = year if year in years else (self._today.year if self._today.year in years else years[-1])
        moves = [m for m in account.moves if m.entry.day.year == year]
        month_options = sorted({m.month for m in moves}, reverse=True)
        month = month if month in month_options else (month_options[0] if month_options else None)
        last = loaded.statements[-1] if loaded.statements else None

        balances = self._balances(loaded)
        months = self._months(account, moves, year, balances)
        saidas = sum((m.value for m in moves if m.counted and m.direction == SAIDA), D(0))
        entradas = sum((m.value for m in moves if m.counted and m.direction == ENTRADA), D(0))
        ignored = sum((m.value for m in moves if not m.counted), D(0))
        fixed = sum((r.monthly for r in account.recurring), D(0))

        return SummaryOut(
            today=self._today,
            year=year,
            years=years,
            statements=[
                StatementOut(
                    file=s.file_name,
                    start=s.start,
                    end=s.end,
                    opening=_f(s.opening),
                    closing=_f(s.closing),
                    entries=len(s.entries),
                    checked=not s.problems
                    and s.opening is not None
                    and s.closing is not None
                    and s.opening + sum((e.amount for e in s.entries), D(0)) == s.closing,
                )
                for s in reversed(loaded.statements)
            ],
            balance=_f(last.closing) if last else None,
            balance_day=last.end if last else None,
            kpis={
                "saidas": _f(saidas),
                "entradas": _f(entradas),
                "ignorado": _f(ignored),
                "fixas": _f(fixed),
                "meses": float(len({m.month for m in moves})),
            },
            months=months,
            insights=[InsightOut(**i) for i in self._insights(moves, account, months)],
            categories=self._categories(moves),
            ignored=self._ignored(moves),
            recurring=[
                RecurringOut(name=r.name, category=r.category, monthly=_f(r.monthly), months=r.months)
                for r in account.recurring
            ],
            month=month,
            detail=self._detail(account, month, balances, loaded.statements[-1].end if loaded.statements else None),
            year_in_groups=self._year_groups(moves, entrada=True),
            year_out_groups=self._year_groups(moves, entrada=False),
            month_options=month_options,
            movements=[
                MovementOut(
                    day=m.entry.day,
                    kind=m.entry.kind,
                    name=m.name,
                    key=m.key,
                    direction=m.direction,
                    amount=_f(m.entry.amount),
                    category=m.category,
                    source=m.source,
                    reason=m.reason,
                    by_amount=m.by_amount,
                )
                for m in sorted((m for m in moves if m.month == month), key=lambda m: m.entry.day, reverse=True)
            ],
            counterparts=self._counterparts(account.moves),
            saida_options=[c for _, names in self._tax.options(SAIDA) for c in names],
            entrada_options=[c for _, names in self._tax.options(ENTRADA) for c in names],
            saida_groups=[{"group": g, "categories": n} for g, n in self._tax.options(SAIDA)],
            entrada_groups=[{"group": g, "categories": n} for g, n in self._tax.options(ENTRADA)],
            ignore_label=IGNORE,
            problems=loaded.problems,
        )

    # ---- partes ---------------------------------------------------------------------------

    @staticmethod
    def _balances(loaded) -> dict[str, Decimal]:
        """Saldo no fim de cada mês: saldo inicial do primeiro extrato + todos os lançamentos (já conferidos)."""
        if not loaded.statements or loaded.statements[0].opening is None:
            return {}
        running, out = loaded.statements[0].opening, {}
        for e in loaded.entries:
            running += e.amount
            out[f"{e.day:%Y-%m}"] = running
        return out

    def _months(
        self, account: Account, moves: list[Movement], year: int, balances: dict[str, Decimal]
    ) -> list[MonthOut]:
        future = set(account.future_months(year, self._today))
        fixed = sum((r.monthly for r in account.recurring), D(0))
        out = []
        for n in range(1, 13):
            key = f"{year}-{n:02d}"
            these = [m for m in moves if m.month == key]
            by_category: dict[str, Decimal] = defaultdict(Decimal)
            for m in these:
                if m.counted and m.direction == SAIDA:
                    by_category[m.category] += m.value
            out.append(
                MonthOut(
                    month=key,
                    entrou=_f(sum((m.entry.amount for m in these if m.entry.amount > 0), D(0))),
                    saiu=_f(sum((-m.entry.amount for m in these if m.entry.amount < 0), D(0))),
                    balance_end=_f(balances.get(key)),
                    saidas=_f(sum(by_category.values(), D(0))),
                    entradas=_f(sum((m.value for m in these if m.counted and m.direction == ENTRADA), D(0))),
                    ignored=_f(sum((m.value for m in these if not m.counted), D(0))),
                    projected=_f(fixed if key in future else D(0)),
                    by_category={k: _f(v) for k, v in by_category.items()},
                )
            )
        return out

    @staticmethod
    def _categories(moves: list[Movement]) -> list[CategoryOut]:
        groups: dict[tuple[str, str], list[Movement]] = defaultdict(list)
        for m in moves:
            if m.counted:
                groups[(m.direction, m.category)].append(m)
        rows = [
            CategoryOut(category=c, direction=d, total=_f(sum((m.value for m in ms), D(0))), count=len(ms))
            for (d, c), ms in groups.items()
        ]
        return sorted(rows, key=lambda r: (r.direction != SAIDA, -r.total))

    @staticmethod
    def _ignored(moves: list[Movement]) -> list[IgnoredOut]:
        groups: dict[str, list[Movement]] = defaultdict(list)
        for m in moves:
            if not m.counted:
                groups[m.reason or "Você marcou para não contar"].append(m)
        rows = [
            IgnoredOut(reason=r, total=_f(sum((m.value for m in ms), D(0))), count=len(ms)) for r, ms in groups.items()
        ]
        return sorted(rows, key=lambda r: -r.total)

    @staticmethod
    def _counterparts(moves: list[Movement]) -> list[CounterpartOut]:
        groups: dict[tuple[str, str], list[Movement]] = defaultdict(list)
        for m in moves:
            groups[(m.direction, m.key)].append(m)
        rows = []
        for (direction, key), ms in groups.items():
            latest = max(ms, key=lambda m: m.entry.day)
            rows.append(
                CounterpartOut(
                    key=key,
                    direction=direction,
                    name=latest.name,
                    kind=latest.entry.kind,
                    count=len(ms),
                    total=_f(sum((m.value for m in ms), D(0))),
                    category=latest.category,
                    source=latest.source,
                    last_day=latest.entry.day,
                )
            )
        return sorted(rows, key=lambda r: -r.total)

    def _insights(self, moves: list[Movement], account: Account, months: list[MonthOut]) -> list[dict]:
        out: list[dict] = []
        out_moves = [m for m in moves if m.counted and m.direction == SAIDA]
        total_out = sum((m.value for m in out_moves), D(0))
        if not out_moves:
            return out

        pending: dict[str, Decimal] = defaultdict(Decimal)
        for m in out_moves:
            if m.category == UNCATEGORIZED:
                pending[m.name] += m.value
        if pending:
            top = sorted(pending.items(), key=lambda kv: -kv[1])[:3]
            out.append(
                {
                    "tone": "warn",
                    "title": f"{_brl(sum(pending.values(), D(0)))} sem categoria",
                    "detail": f"{len(pending)} destino(s), os maiores: "
                    + ", ".join(f"{n} ({_brl(v)})" for n, v in top)
                    + ". Categorize em Categorizar para os números ficarem certos.",
                }
            )

        people: dict[str, Decimal] = defaultdict(Decimal)
        for m in out_moves:
            if m.category == PEOPLE:
                people[m.name] += m.value
        if people:
            value = sum(people.values(), D(0))
            top = sorted(people.items(), key=lambda kv: -kv[1])[:3]
            out.append(
                {
                    "tone": "info",
                    "title": f"Pix para pessoas: {_brl(value)} ({value / total_out * 100:.0f}% das saídas)",
                    "detail": "Quem mais recebeu: "
                    + ", ".join(f"{n} ({_brl(v)})" for n, v in top)
                    + '. Se algum for aluguel, conta dividida ou dinheiro seu, mude a categoria (ou marque "Não contar").',
                }
            )

        by_cat: dict[str, Decimal] = defaultdict(Decimal)
        for m in out_moves:
            by_cat[m.category] += m.value
        known = [(c, v) for c, v in sorted(by_cat.items(), key=lambda kv: -kv[1]) if c not in (UNCATEGORIZED, PEOPLE)]
        if known:
            c, v = known[0]
            out.append(
                {
                    "tone": "info",
                    "title": f"Maior saída: {c}",
                    "detail": f"{_brl(v)} no ano ({v / total_out * 100:.0f}% do que saiu da conta).",
                }
            )

        bets_out = by_cat.get("Apostas", D(0))
        bets_in = sum(
            (m.value for m in moves if m.counted and m.direction == ENTRADA and m.category == "Prêmios de apostas"),
            D(0),
        )
        if bets_out:
            net = bets_in - bets_out
            out.append(
                {
                    "tone": "warn" if net < 0 else "info",
                    "title": f"Apostas: {'perdeu' if net < 0 else 'ganhou'} {_brl(abs(net))} no ano",
                    "detail": f"Saíram {_brl(bets_out)} e voltaram {_brl(bets_in)}.",
                }
            )

        if account.recurring:
            fixed = sum((r.monthly for r in account.recurring), D(0))
            names = ", ".join(r.name for r in account.recurring[:4])
            out.append(
                {
                    "tone": "info",
                    "title": f"Saídas fixas: cerca de {_brl(fixed)} por mês",
                    "detail": f"Se repetem todo mês: {names}{'...' if len(account.recurring) > 4 else ''}. Entram como previsão nos meses sem extrato.",
                }
            )

        with_data = [m for m in months if m.saidas]
        if len(with_data) >= 3:
            last, previous = with_data[-1], with_data[:-1]
            avg = sum(m.saidas for m in previous) / len(previous)
            change = (last.saidas - avg) / avg if avg else 0
            if abs(change) >= 0.15:
                out.append(
                    {
                        "tone": "warn" if change > 0 else "ok",
                        "title": f"{'Mais' if change > 0 else 'Menos'} saídas no último mês: {change * 100:+.0f}%",
                        "detail": f"{_brl(D(str(last.saidas)))} contra a média de {_brl(D(str(round(avg, 2))))} dos meses anteriores.",
                    }
                )

        ignored = sum((m.value for m in moves if not m.counted), D(0))
        if ignored:
            out.append(
                {
                    "tone": "ok",
                    "title": f"{_brl(ignored)} ficaram fora da conta",
                    "detail": "Salário, fatura do cartão Itaú e investimentos: já contam em outra fonte ou não são gasto nem renda.",
                }
            )
        return out

    @staticmethod
    def _year_groups(moves: list[Movement], entrada: bool) -> list[GroupRowOut]:
        ins, outs, n_in, n_out = group_totals(moves)
        values, counts = (ins, n_in) if entrada else (outs, n_out)
        months = max(len({m.month for m in moves}), 1)
        rows = [
            GroupRowOut(label=k, value=_f(v), count=counts[k], average=_f(v / months)) for k, v in values.items() if v
        ]
        return sorted(rows, key=lambda r: -r.value)

    @staticmethod
    def _month_groups(account: Account, month: str) -> tuple[list[GroupRowOut], list[GroupRowOut]]:
        """Entradas e saídas do mês por grupo, com a média dos até 6 meses inteiros anteriores."""
        these = [m for m in account.moves if m.month == month]
        previous = [x for x in account.months if x < month][-6:]
        ins, outs, n_in, n_out = group_totals(these)
        p_in, p_out, _, _ = group_totals([m for m in account.moves if m.month in previous])
        n = len(previous)

        def rows(values, counts, prev):
            labels = set(values) | {k for k, v in prev.items() if n and v / n >= 50}
            out = [
                GroupRowOut(
                    label=k,
                    value=_f(values.get(k, D(0))),
                    count=counts.get(k, 0),
                    average=_f(prev.get(k, D(0)) / n) if n else None,
                )
                for k in labels
            ]
            return sorted(out, key=lambda r: (-r.value, -(r.average or 0)))

        return rows(ins, n_in, p_in), rows(outs, n_out, p_out)

    # ---- visão de um mês (como a "fatura atual" dos cartões) -----------------------------

    def _detail(
        self, account: Account, month: str | None, balances: dict[str, Decimal], last_day: date | None
    ) -> MonthDetailOut | None:
        if not month:
            return None
        these = [m for m in account.moves if m.month == month]
        spent = [m for m in these if m.counted and m.direction == SAIDA]
        y, mo = map(int, month.split("-"))
        month_end = date(y, mo, calendar.monthrange(y, mo)[1])
        partial = bool(last_day and f"{last_day:%Y-%m}" == month and last_day < month_end)
        seen_until = last_day if partial else month_end

        by_cat: dict[str, Decimal] = defaultdict(Decimal)
        for m in spent:
            by_cat[m.category] += m.value
        previous = [x for x in account.months if x < month][-6:]
        prev_cat: dict[str, Decimal] = defaultdict(Decimal)
        prev_total = D(0)
        for m in account.moves:
            if m.month in previous and m.counted and m.direction == SAIDA:
                prev_cat[m.category] += m.value
                prev_total += m.value
        n = len(previous)
        rows = []
        shown = set(by_cat) | {c for c, v in prev_cat.items() if n and v / n >= 100}
        for cat in sorted(shown, key=lambda c: (-by_cat.get(c, D(0)), -prev_cat.get(c, D(0)))):
            value = by_cat.get(cat, D(0))
            avg = prev_cat.get(cat, D(0)) / n if n else None
            rows.append(
                CategoryRowOut(
                    category=cat, value=_f(value), average=_f(avg), delta=_f(value - avg) if avg is not None else None
                )
            )

        groups: dict[str, list[Movement]] = defaultdict(list)
        for m in spent:
            groups[m.key].append(m)
        top = sorted(
            (
                TopOut(
                    name=ms[0].name, category=ms[0].category, count=len(ms), total=_f(sum((m.value for m in ms), D(0)))
                )
                for ms in groups.values()
            ),
            key=lambda t: -t.total,
        )[:8]
        paid = {m.key for m in spent}
        pending = [
            PendingOut(name=r.name, category=r.category, expected=_f(r.monthly))
            for r in account.recurring
            if partial and r.key not in paid
        ]

        detail = MonthDetailOut(
            month=month,
            partial=partial,
            last_day=seen_until,
            entrou=_f(sum((m.entry.amount for m in these if m.entry.amount > 0), D(0))),
            saiu=_f(sum((-m.entry.amount for m in these if m.entry.amount < 0), D(0))),
            saidas=_f(sum((m.value for m in spent), D(0))),
            entradas=_f(sum((m.value for m in these if m.counted and m.direction == ENTRADA), D(0))),
            ignored=_f(sum((m.value for m in these if not m.counted), D(0))),
            salary=_f(sum((m.value for m in these if m.tag is Tag.SALARY), D(0))),
            average_saidas=_f(prev_total / n) if n else None,
            previous=n,
            balance_end=_f(balances.get(month)),
            categories=rows,
            top=top,
            pending=pending,
            insights=[],
        )
        detail.insights = [InsightOut(**i) for i in _month_insights(detail, spent, partial, seen_until)]
        detail.in_groups, detail.out_groups = self._month_groups(account, month)
        return detail


def _month_insights(d: MonthDetailOut, spent: list[Movement], partial: bool, seen_until: date) -> list[dict]:
    out: list[dict] = []
    brl = lambda v: _brl(D(str(v)))  # noqa: E731
    if d.average_saidas:
        ratio = d.saidas / d.average_saidas
        if partial:
            out.append(
                {
                    "tone": "warn" if ratio > 1 else "info",
                    "title": f"Até {seen_until:%d/%m}: {ratio * 100:.0f}% do gasto de um mês normal",
                    "detail": f"Saíram {brl(d.saidas)}; a média dos últimos {d.previous} meses inteiros é {brl(d.average_saidas)}.",
                }
            )
        elif abs(ratio - 1) >= 0.1:
            out.append(
                {
                    "tone": "warn" if ratio > 1 else "ok",
                    "title": f"{'Gastou mais' if ratio > 1 else 'Gastou menos'} que a média: {(ratio - 1) * 100:+.0f}%",
                    "detail": f"{brl(d.saidas)} contra {brl(d.average_saidas)} de média nos {d.previous} meses anteriores.",
                }
            )
    if not partial:
        above = [
            c
            for c in d.categories
            if c.delta and c.average is not None and c.delta > max(200, c.average * 0.3) and c.category != UNCATEGORIZED
        ]
        for c in sorted(above, key=lambda c: -c.delta)[:2]:
            out.append(
                {
                    "tone": "warn",
                    "title": f"{c.category} acima do normal: +{brl(c.delta)}",
                    "detail": f"{brl(c.value)} neste mês; a média é {brl(c.average)}.",
                }
            )
    if d.top:
        t = d.top[0]
        out.append(
            {
                "tone": "info",
                "title": f"Para onde mais foi: {t.name}",
                "detail": f"{brl(t.total)} em {t.count} lançamento(s) · {t.category}.",
            }
        )
    if d.pending:
        total = sum((D(str(p.expected)) for p in d.pending), D(0))
        out.append(
            {
                "tone": "info",
                "title": f"Ainda devem sair cerca de {_brl(total)} este mês",
                "detail": "Saídas fixas que ainda não apareceram: "
                + ", ".join(p.name for p in d.pending[:4])
                + ("..." if len(d.pending) > 4 else "")
                + ".",
            }
        )
    result = D(str(d.entrou)) - D(str(d.saiu))
    out.append(
        {
            "tone": "ok" if result >= 0 else "warn",
            "title": f"O saldo da conta {'subiu' if result >= 0 else 'caiu'} {_brl(abs(result))} no mês",
            "detail": f"Entraram {brl(d.entrou)} (com salário) e saíram {brl(d.saiu)} (com fatura do cartão e investimentos).",
        }
    )
    uncategorized = sum((m.value for m in spent if m.category == UNCATEGORIZED), D(0))
    if uncategorized:
        out.append(
            {
                "tone": "warn",
                "title": f"{_brl(uncategorized)} sem categoria neste mês",
                "detail": "Escolha a categoria na lista de lançamentos abaixo.",
            }
        )
    return out
