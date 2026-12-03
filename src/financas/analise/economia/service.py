"""Onde economizar: com quanto você ganha, quanto deveria sobrar, onde cortar e quando a reserva fica pronta.

Tudo é POR MÊS. Duas bases, de propósito:
- Gastos e cortes: os últimos 3 meses inteiros de extrato (como você vive hoje). O que não aparece há
  mais de 45 dias (ex.: apostas) saiu da sua vida: vai para "você já parou", não vira sugestão de corte.
- Renda: a média do ano, porque 13º, férias e hora extra variam muito de um mês para outro.
- Renda recorrente: salário (13º, férias e hora extra entram na média, porque são dinheiro do ano),
  ajuda da família, Mercado Livre. Entradas pontuais (restituição, seguro, Pix avulsos) ficam à parte.
- Gastos: compras dos cartões (pela data da compra) + saídas da conta, por categoria
  (core/categorias.py). Negócios (fornecedor x compradores) entram pelo resultado.
  Dívidas que já acabaram (ex.: empréstimo quitado) saem do "mês típico".
- Regra 50/30/20: necessidades até 50% da renda, desejos até 30%, guardar 20%.
- Plano: cortes realistas nos desejos, do maior para o menor, até fechar a meta de guardar.
- Reserva de emergência: N meses de gastos essenciais.
Suas escolhas (meta, reserva) ficam em store.py; necessidade x desejo e o orçamento, em budget.py.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.analise.economia.budget import CategoryUse, Cut, budget, kind_of, stopped
from financas.analise.economia.store import Settings, SettingsStore
from financas.gastos.api import (
    OTHER_CARD,
    PEOPLE,
    SAIDA,
    UNCATEGORIZED,
    Tag,
    card_rules,
    categorize,
    display_names,
    load_account,
    load_cards,
)

D = Decimal
# Necessidade x desejo, meses recentes e "você parou" vêm das suas preferências (core/preferences.py).
UNKNOWN = {UNCATEGORIZED, PEOPLE}
BUSINESS_GROUP = "Negócios"


# ---- dados --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Spend:
    day: date
    name: str
    category: str
    amount: Decimal
    origin: str
    group: str = ""

    @property
    def month(self) -> str:
        return f"{self.day:%Y-%m}"


def collect(ctx) -> tuple[list[Spend], list, list[str], list[str]]:
    """Gastos (cartões + conta), lançamentos da conta, meses inteiros de extrato e avisos."""
    problems: list[str] = []
    spends: list[Spend] = []
    cards = load_cards(ctx)
    problems += cards.problems
    card_spends = categorize(cards.statements, card_rules(ctx), ctx.taxonomy())
    names = display_names(card_spends)
    bank = {s.card: s.bank for s in cards.statements}
    for sp in card_spends:
        t = sp.txn
        if t.kind == "pagamento":
            continue
        category, group = sp.category, sp.group  # o IOF já vem dividido entre as compras que o geraram
        spends.append(
            Spend(t.day, names.get(t.merchant, t.description), category, t.amount, f"Cartão {bank[sp.card]}", group)
        )
    moves, months = [], []
    loaded, account = load_account(ctx)
    problems += loaded.problems
    if account is not None:
        moves, months = account.moves, account.months
        for m in moves:
            if m.direction == SAIDA and m.counted and m.category != OTHER_CARD:
                spends.append(Spend(m.entry.day, m.name, m.category, m.value, "Conta corrente", m.group))
    return spends, moves, months, problems


# ---- relatório ------------------------------------------------------------------------------


@dataclass
class Line:
    label: str
    monthly: Decimal
    detail: str = ""


@dataclass
class Report:
    months: list[str]
    settings: Settings
    income: list[Line]  # renda recorrente
    extras: list[Line]  # entradas pontuais (não contam na meta)
    business: Decimal | None  # resultado dos negócios por mês (compradores - fornecedores)
    spending: Decimal  # gasto típico por mês
    ended: list[Line]  # dívidas que já acabaram (fora do mês típico)
    categories: list[CategoryUse]
    cuts: list[Cut]
    saved_in_period: Decimal  # aplicado - resgatado nos cofrinhos no período
    problems: list[str]
    recent: list[str] = field(default_factory=list)  # meses usados para os gastos
    business_lines: list[Line] = field(default_factory=list)  # resultado de cada negócio por mês
    variable: list[Line] = field(default_factory=list)  # renda variável: aparece, mas não entra no orçamento

    @property
    def income_total(self) -> Decimal:
        return sum((i.monthly for i in self.income), D(0))

    @property
    def leftover(self) -> Decimal:
        """Renda fixa - gastos. A renda variável não entra: não é certo que venha."""
        return self.income_total - self.spending

    @property
    def variable_total(self) -> Decimal:
        return sum((v.monthly for v in self.variable), D(0))

    def share(self, kind: str) -> Decimal:
        return sum((c.monthly for c in self.categories if c.kind == kind), D(0))


def normal_salary(ctx, year: int) -> tuple[Decimal, str] | None:
    """Salário de um mês normal: o mês mais recente com adiantamento + folha e sem hora extra, 13º, férias ou PLR."""
    from financas.analise.extrato.api import salary_statement

    by: dict[str, list] = defaultdict(list)
    for d in salary_statement(ctx, year).deposits:
        if d.payslip:
            by[d.payslip.competence].append(d)
    for competence in sorted(by, reverse=True):
        deposits = by[competence]
        kinds = {d.payslip.kind.value for d in deposits}
        groups = {g for d in deposits for g in d.earnings}
        if kinds == {"adiantamento", "folha"} and groups <= {"Adiantamento", "Salário"}:
            return sum((d.amount for d in deposits), D(0)), competence
    return None


def _current_fixed_income(moves, today: date, window: int = 3) -> list[Line]:
    """Entrada fixa (ajuda da família): o valor típico dos últimos meses (mediana), não a média do ano.

    Ex.: a mãe passou a mandar R$ 280 todo dia 1 em setembro; antes eram valores menores e soltos.
    """
    import statistics

    index = today.year * 12 + today.month - 1
    recent = [f"{(index - k) // 12}-{(index - k) % 12 + 1:02d}" for k in range(window)]
    per: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for m in moves:
        if m.counted and m.group == "Família" and m.entry.amount > 0 and m.month in recent:
            per[m.category][m.month] += m.value
    out = []
    for category, by_month in per.items():
        typical = D(str(statistics.median(by_month.get(mm, D(0)) for mm in recent)))
        if typical > 0:
            out.append(Line(category, typical, f"valor atual (últimos {window} meses)"))
    return out


def _load_businesses(root) -> list[tuple[str, str, str]]:
    """(nome, categoria de entrada, categoria de saída) de data/conta/negocios.json.

    A tela Negócios saiu para ser refeita a partir do mapa de Pix; até lá, esta leitura fica aqui.
    """
    path = root / "negocios.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return [(b["nome"], b["entrada"], b["saida"]) for b in data]


def _businesses(ctx, moves, period: list[Spend], recent: list[str], r: Decimal) -> list[Line]:
    """Resultado por mês de cada negócio: o que entrou dos clientes menos o que saiu para fornecedor/estoque."""
    lines = []
    for name, income_category, cost_category in _load_businesses(ctx.settings.sources.conta):
        income = sum(
            (
                m.value
                for m in moves
                if m.month in recent and m.counted and m.category == income_category and m.entry.amount > 0
            ),
            D(0),
        )
        cost = sum((s.amount for s in period if s.category == cost_category), D(0))
        if income or cost:
            lines.append(Line(name, (income - cost) / r, f"recebido {_brl(income / r)} − pago {_brl(cost / r)}"))
    sales = sum((m.value for m in moves if m.month in recent and m.tag is Tag.OWN_SALES and m.entry.amount > 0), D(0))
    ml_costs = ctx.preferences().custos_mercado_livre  # estoque: compra do fornecedor + IOF + imposto de importação
    stock = sum((s.amount for s in period if s.category in ml_costs), D(0))
    if sales or stock:
        lines.append(
            Line(
                "Mercado Livre",
                (sales - stock) / r,
                f"vendas {_brl(sales / r)} − estoque {_brl(stock / r)} (o estoque ainda vai virar venda)",
            )
        )
    return lines


def _brl(v: Decimal) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fixed_monthly(ctx, today: date) -> dict[str, Decimal]:
    """Valor por mês das despesas fixas cujo nome é a própria categoria (Aluguel, Condomínio, Luz, Terapia...)."""
    from financas.gastos.api import fixed_expenses as fixed_build

    tax = ctx.taxonomy()
    out = {}
    for item in fixed_build(ctx, today).items:
        if not item.hidden and (SAIDA, item.name) in tax.categories:
            out[item.name] = item.monthly
    return out


def build(ctx, today: date) -> Report:
    prefs = ctx.preferences()
    settings = SettingsStore(ctx.settings.sources.processed / "economia.json").load()
    spends, moves, all_months, problems = collect(ctx)
    months = [m for m in all_months if m.startswith(f"{today.year}-")] or all_months[-6:]
    n = D(max(len(months), 1))
    tax = ctx.taxonomy()

    # renda recorrente e extras
    inc: dict[str, Decimal] = defaultdict(Decimal)
    extra: dict[str, Decimal] = defaultdict(Decimal)
    saved = D(0)
    for m in moves:
        if m.month not in months:
            continue
        if m.tag is Tag.INVESTMENT:
            saved += -m.entry.amount
            continue
        if m.entry.amount <= 0:
            continue
        if m.tag is Tag.SALARY:
            inc["Salário (com 13º, férias e hora extra)"] += m.value
        elif m.tag is Tag.OWN_SALES:
            continue  # vendas do Mercado Livre: entram no resultado do negócio (abaixo), com o estoque
        elif m.counted and m.group == BUSINESS_GROUP:
            continue  # negócios: entram pelo resultado (abaixo)
        elif m.counted and m.group == "Família":
            continue  # entrada fixa: vale o valor de agora (abaixo), não a média do ano
        elif m.counted:
            extra[m.category] += m.value
    # renda fixa = só o que é certo: o salário de um mês normal (sem hora extra, 13º, férias, PLR)
    salary_avg = inc.get("Salário (com 13º, férias e hora extra)", D(0)) / n
    normal = normal_salary(ctx, today.year)
    if normal:
        value, competence = normal
        income = [
            Line(
                "Salário de um mês normal",
                value,
                f"{competence[5:]}/{competence[:4]}: adiantamento + folha, sem hora extra, 13º, férias e PLR",
            )
        ]
    else:
        value = salary_avg
        income = [Line("Salário (média do ano)", salary_avg, "não achei um mês sem extras; usando a média")]
    variable = []
    if salary_avg > value:
        variable.append(
            Line(
                "Hora extra, 13º, férias e PLR",
                salary_avg - value,
                f"média do ano; o salário médio foi {_brl(salary_avg)}/mês",
            )
        )
    variable += _current_fixed_income(moves, today)
    extras = [Line(k, v / n) for k, v in sorted(extra.items(), key=lambda kv: -kv[1]) if v]

    # gastos: os últimos meses inteiros (como você vive hoje); renda: o ano (13º, férias e hora extra variam muito)
    recent = all_months[-prefs.meses_recentes :]
    previous = all_months[-2 * prefs.meses_recentes : -prefs.meses_recentes]
    r = D(max(len(recent), 1))
    last_day = max((s.day for s in spends), default=today)
    period = [s for s in spends if s.month in recent]
    business_lines = _businesses(ctx, moves, period, recent, r)
    business = sum((b.monthly for b in business_lines), D(0)) if business_lines else None
    variable += [Line(f"Negócio: {b.label}", b.monthly, b.detail) for b in business_lines]

    last_seen: dict[str, date] = {}
    year_total: dict[str, Decimal] = defaultdict(Decimal)
    for s in spends:
        if s.amount > 0 and s.group != BUSINESS_GROUP:
            last_seen[s.category] = max(last_seen.get(s.category, s.day), s.day)
            if s.month in months:
                year_total[s.category] += s.amount

    per_cat: dict[str, list[Spend]] = defaultdict(list)
    for s in period:
        if s.group != BUSINESS_GROUP:
            per_cat[s.category].append(s)
    categories, ended = [], []
    for cat, items in per_cat.items():
        total = sum((s.amount for s in items), D(0))
        if total <= 0:
            continue
        group = items[0].group or tax.group(cat)
        kind = "não identificado" if cat in UNKNOWN else kind_of(cat, group, prefs)
        if stopped(cat, group, kind, last_seen, last_day, prefs):
            continue  # parou: vai para "você já parou" (abaixo), não para o mês típico nem para os cortes
        by_place: dict[str, Decimal] = defaultdict(Decimal)
        for s in items:
            by_place[s.name] += s.amount
        before = sum((s.amount for s in spends if s.category == cat and s.month in previous), D(0)) / max(
            len(previous), 1
        )
        now = total / r
        categories.append(
            CategoryUse(
                cat,
                group,
                kind,
                now,
                [(k, v / r) for k, v in sorted(by_place.items(), key=lambda kv: -kv[1])[:3]],
                (now - before) / before if previous and before >= 50 else None,
            )
        )  # sem base mínima a % não diz nada
    # o que parou (ou acabou): aparecia no ano, mas não há mais de STOPPED_DAYS dias
    for cat, total in year_total.items():
        seen = last_seen.get(cat)
        group = tax.group(cat)
        kind = kind_of(cat, group, prefs)
        if seen and stopped(cat, group, kind, last_seen, last_day, prefs) and total / n >= 30 and cat not in UNKNOWN:
            ended.append(Line(cat, total / n, f"última vez em {seen:%d/%m}"))
    ended.sort(key=lambda e: -e.monthly)
    # despesa fixa (aluguel, condomínio, luz...) vale pelo valor do mês, não pela média: um aluguel pago
    # no fim do mês anterior deixa um mês "sem aluguel" e a média sai errada
    fixed = _fixed_monthly(ctx, today)
    for c in categories:
        if c.category in fixed:
            c.monthly = fixed[c.category]
    categories.sort(key=lambda c: -c.monthly)
    spending = sum((c.monthly for c in categories), D(0))

    report = Report(
        months,
        settings,
        income,
        extras,
        business,
        spending,
        ended,
        categories,
        [],
        saved,
        problems,
        recent,
        business_lines,
        variable,
    )
    report.cuts = budget(categories, report.income_total * (1 - settings.goal_pct / 100), prefs.orcamento_manter)
    return report
