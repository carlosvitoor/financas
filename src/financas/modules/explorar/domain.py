"""Motor de consulta da tela "Monte sua visão": filtra, agrupa e mede qualquer Dataset (core/datasets.py).

Função pura: recebe a tabela e a pergunta, devolve a resposta. Não sabe de onde vêm os dados.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Iterable

from ...core.datasets import BOOL, DATE, HOURS, MONEY, MONTH, NUMBER, TEXT, Dataset, Field

D = Decimal
PERCENT = "percent"
MONEY_PER_HOUR = "money_per_hour"
EMPTY = ""            # chave de grupo para valor em branco
OTHERS = "__outros__"  # séries além do limite viram uma só
MAX_SERIES = 12

BUCKETS = {
    DATE: ("day", "week", "month", "quarter", "year", "weekday"),
    MONTH: ("month", "quarter", "year"),
}
AGGS = ("sum", "avg", "min", "max", "count", "count_distinct", "ratio", "share")
OPS = ("in", "not_in", "gte", "lte", "contains", "last_days", "year")


class QueryError(ValueError):
    """Pergunta que não faz sentido para a fonte (campo inexistente, soma de texto...)."""


@dataclass(frozen=True)
class Dimension:
    field: str
    bucket: str | None = None


@dataclass(frozen=True)
class Measure:
    agg: str
    field: str | None = None
    field2: str | None = None   # só na razão: field ÷ field2


@dataclass(frozen=True)
class Filter:
    field: str
    op: str
    value: Any


@dataclass(frozen=True)
class Query:
    measures: tuple[Measure, ...]
    group: Dimension | None = None
    split: Dimension | None = None
    filters: tuple[Filter, ...] = ()
    sort: str = "key"           # "key" (ordem natural) | "desc" | "asc" (pela 1ª métrica)
    limit: int | None = None    # só os N primeiros grupos depois de ordenar


@dataclass(frozen=True)
class MeasureInfo:
    label: str
    kind: str


@dataclass
class Result:
    measures: list[MeasureInfo]
    groups: list[str]
    splits: list[str]
    cells: dict[tuple[str, str], list[float | None]]   # (grupo, série) -> valores
    group_totals: dict[str, list[float | None]]
    split_totals: dict[str, list[float | None]]
    total: list[float | None]
    row_count: int
    hidden_groups: int = 0
    group_kind: str | None = None
    split_kind: str | None = None
    group_bucket: str | None = None
    split_bucket: str | None = None


@dataclass
class FieldInfo:
    field: Field
    values: list[str] = field(default_factory=list)   # texto/sim-não: valores mais frequentes
    first: str | None = None                          # data/mês: o menor e o maior
    last: str | None = None


# -- chaves de agrupamento ---------------------------------------------------------------


def bucket_key(value: Any, kind: str, bucket: str | None) -> str:
    if value is None or value == "":
        return EMPTY
    if kind == DATE:
        bucket = bucket or "month"
        if bucket == "day":
            return value.isoformat()
        if bucket == "week":
            return (value - timedelta(days=value.weekday())).isoformat()
        if bucket == "weekday":
            return str(value.weekday())
        return _from_month(f"{value:%Y-%m}", bucket)
    if kind == MONTH:
        return _from_month(value, bucket or "month")
    if kind == BOOL:
        return "Sim" if value else "Não"
    return str(value)


def _from_month(month: str, bucket: str) -> str:
    if bucket == "year":
        return month[:4]
    if bucket == "quarter":
        return f"{month[:4]}-T{(int(month[5:7]) - 1) // 3 + 1}"
    return month[:7]


def _default_bucket(f: Field, bucket: str | None) -> str | None:
    if f.kind not in BUCKETS:
        return None
    if bucket is None:
        return "month"
    if bucket not in BUCKETS[f.kind]:
        raise QueryError(f"\"{f.label}\" não agrupa por {bucket}.")
    return bucket


# -- filtros -----------------------------------------------------------------------------


def _number(value: Any) -> Decimal:
    try:
        return D(str(value).replace(",", "."))
    except Exception as error:  # noqa: BLE001 - entrada do usuário
        raise QueryError(f"\"{value}\" não é um número.") from error


def _comparable(value: Any, kind: str) -> Any:
    if kind == DATE:
        return value.isoformat() if isinstance(value, date) else str(value)[:10]
    if kind == MONTH:
        return str(value)[:7]
    if kind in (MONEY, HOURS, NUMBER):
        return _number(value)
    return str(value)


def _matcher(f: Field, flt: Filter, today: date):
    op, value = flt.op, flt.value
    if op not in OPS:
        raise QueryError(f"Filtro desconhecido: {op}.")
    if op in ("in", "not_in"):
        wanted = {str(v) for v in (value if isinstance(value, (list, tuple)) else [value])}
        inside = op == "in"
        return lambda v: (bucket_key(v, f.kind, "day" if f.kind == DATE else None) in wanted) == inside
    if op == "contains":
        needle = str(value).lower()
        return lambda v: v is not None and needle in str(v).lower()
    if op == "last_days":
        if f.kind not in (DATE, MONTH):
            raise QueryError(f"\"{f.label}\" não é uma data.")
        since = today - timedelta(days=int(_number(value)) - 1)
        floor = since.isoformat() if f.kind == DATE else f"{since:%Y-%m}"
        return lambda v: v is not None and _comparable(v, f.kind) >= floor
    if op == "year":
        if f.kind not in (DATE, MONTH):
            raise QueryError(f"\"{f.label}\" não é uma data.")
        year = str(int(_number(value)))
        return lambda v: v is not None and _comparable(v, f.kind)[:4] == year
    bound = _comparable(value, f.kind)
    if op == "gte":
        return lambda v: v is not None and _comparable(v, f.kind) >= bound
    return lambda v: v is not None and _comparable(v, f.kind) <= bound


def apply_filters(dataset: Dataset, filters: Iterable[Filter], today: date) -> list[dict]:
    checks = [(flt.field, _matcher(_field(dataset, flt.field), flt, today)) for flt in filters]
    return [row for row in dataset.rows if all(check(row.get(name)) for name, check in checks)]


# -- métricas ----------------------------------------------------------------------------


def _field(dataset: Dataset, field_id: str | None) -> Field:
    f = dataset.field(field_id) if field_id else None
    if f is None:
        raise QueryError(f"Campo desconhecido: {field_id}.")
    return f


def _numeric(dataset: Dataset, field_id: str | None) -> Field:
    f = _field(dataset, field_id)
    if not f.numeric:
        raise QueryError(f"\"{f.label}\" não é um número: dá para contar, não somar.")
    return f


AGG_LABELS = {"sum": "Soma", "avg": "Média", "min": "Mínimo", "max": "Máximo", "count_distinct": "Distintos"}


def describe(dataset: Dataset, m: Measure) -> MeasureInfo:
    if m.agg not in AGGS:
        raise QueryError(f"Métrica desconhecida: {m.agg}.")
    if m.agg == "count":
        return MeasureInfo("Quantidade de linhas", NUMBER)
    if m.agg == "count_distinct":
        return MeasureInfo(f"{_field(dataset, m.field).label} (distintos)", NUMBER)
    if m.agg == "ratio":
        a, b = _numeric(dataset, m.field), _numeric(dataset, m.field2)
        kind = _ratio_kind(a.kind, b.kind)
        return MeasureInfo(f"{a.label} por hora" if kind == MONEY_PER_HOUR else f"{a.label} ÷ {b.label}", kind)
    f = _numeric(dataset, m.field)
    if m.agg == "share":
        return MeasureInfo(f"% do total de {f.label}", PERCENT)
    return MeasureInfo(f"{AGG_LABELS[m.agg]} de {f.label}", f.kind)


def _ratio_kind(top: str, bottom: str) -> str:
    if top == MONEY and bottom == HOURS:
        return MONEY_PER_HOUR
    if bottom == NUMBER:
        return top
    return NUMBER


def _sum(rows: list[dict], name: str) -> Decimal:
    return sum((D(r[name]) for r in rows if r.get(name) is not None), D(0))


def compute(rows: list[dict], m: Measure, grand: dict[str, Decimal]) -> Decimal | None:
    if m.agg == "count":
        return D(len(rows))
    if m.agg == "count_distinct":
        return D(len({r.get(m.field) for r in rows if r.get(m.field) is not None}))
    if m.agg == "ratio":
        # só linhas com os dois lados: mês com horas mas ainda sem holerite não dilui a razão
        paired = [r for r in rows if r.get(m.field) is not None and r.get(m.field2) is not None]
        bottom = _sum(paired, m.field2)
        return _sum(paired, m.field) / bottom if paired and bottom else None
    if m.agg == "share":
        total = grand[m.field]
        return _sum(rows, m.field) / total * 100 if total else None
    values = [D(r[m.field]) for r in rows if r.get(m.field) is not None]
    if not values:
        return None
    if m.agg == "sum":
        return sum(values, D(0))
    if m.agg == "avg":
        return sum(values, D(0)) / len(values)
    return min(values) if m.agg == "min" else max(values)


def _out(value: Decimal | None) -> float | None:
    return None if value is None else float(round(value, 4))


# -- consulta ----------------------------------------------------------------------------


def run(dataset: Dataset, query: Query, today: date) -> Result:
    if not query.measures:
        raise QueryError("Escolha pelo menos uma métrica.")
    infos = [describe(dataset, m) for m in query.measures]
    rows = apply_filters(dataset, query.filters, today)
    grand = {m.field: _sum(rows, m.field) for m in query.measures if m.agg == "share"}

    group_f = _field(dataset, query.group.field) if query.group else None
    split_f = _field(dataset, query.split.field) if query.split else None
    group_b = _default_bucket(group_f, query.group.bucket) if group_f else None
    split_b = _default_bucket(split_f, query.split.bucket) if split_f else None

    def key(row: dict, f: Field | None, b: str | None) -> str:
        return bucket_key(row.get(f.id), f.kind, b) if f else EMPTY

    by_group: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_group[key(row, group_f, group_b)].append(row)

    first = query.measures[0]
    group_totals = {g: [compute(rs, m, grand) for m in query.measures] for g, rs in by_group.items()}
    groups = _order(list(by_group), group_totals, query.sort, group_f)
    hidden = 0
    if query.limit and len(groups) > query.limit:
        hidden = len(groups) - query.limit
        groups = groups[: query.limit]

    splits: list[str] = []
    split_totals: dict[str, list[float | None]] = {}
    cells: dict[tuple[str, str], list[float | None]] = {}
    if split_f:
        kept_rows = [r for g in groups for r in by_group[g]]
        by_split: dict[str, list[dict]] = defaultdict(list)
        for row in kept_rows:
            by_split[key(row, split_f, split_b)].append(row)
        ranking = {s: [compute(rs, first, grand)] for s, rs in by_split.items()}
        splits = _order(list(by_split), ranking, "key" if split_f.kind in BUCKETS else "desc", split_f)
        if len(splits) > MAX_SERIES:
            keep = set(_order(splits, ranking, "desc", split_f)[: MAX_SERIES - 1])
            splits = [s for s in splits if s in keep] + [OTHERS]
        known = set(splits)
        merged: dict[str, list[dict]] = defaultdict(list)
        for s, rs in by_split.items():
            merged[s if s in known else OTHERS].extend(rs)
        split_totals = {s: [_out(compute(merged[s], m, grand)) for m in query.measures] for s in splits}
        for g in groups:
            parts: dict[str, list[dict]] = defaultdict(list)
            for row in by_group[g]:
                s = key(row, split_f, split_b)
                parts[s if s in known else OTHERS].append(row)
            for s, rs in parts.items():
                cells[(g, s)] = [_out(compute(rs, m, grand)) for m in query.measures]
    else:
        for g in groups:
            cells[(g, EMPTY)] = [_out(v) for v in group_totals[g]]

    return Result(
        measures=infos, groups=groups, splits=splits, cells=cells,
        group_totals={g: [_out(v) for v in group_totals[g]] for g in groups}, split_totals=split_totals,
        total=[_out(compute(rows, m, grand)) for m in query.measures],
        row_count=len(rows), hidden_groups=hidden,
        group_kind=group_f.kind if group_f else None, split_kind=split_f.kind if split_f else None,
        group_bucket=group_b, split_bucket=split_b,
    )


def _order(keys: list[str], totals: dict[str, list], sort: str, f: Field | None) -> list[str]:
    if sort in ("desc", "asc"):
        sign = -1 if sort == "desc" else 1
        return sorted(keys, key=lambda k: (totals[k][0] is None, sign * (totals[k][0] or 0), k))
    if f is not None and f.numeric:
        return sorted(keys, key=lambda k: (k == EMPTY, float(k) if k != EMPTY else 0))
    return sorted(keys, key=lambda k: (k == EMPTY, k.lower()))


def describe_fields(dataset: Dataset, top: int = 300) -> list[FieldInfo]:
    """O que a tela precisa para montar os filtros: valores de texto e o intervalo das datas."""
    out = []
    for f in dataset.fields:
        info = FieldInfo(f)
        if f.kind in (TEXT, BOOL):
            counts = Counter(bucket_key(r.get(f.id), f.kind, None) for r in dataset.rows)
            counts.pop(EMPTY, None)
            info.values = [v for v, _ in counts.most_common(top)]
        elif f.kind in (DATE, MONTH):
            seen = sorted(_comparable(r[f.id], f.kind) for r in dataset.rows if r.get(f.id) is not None)
            info.first, info.last = (seen[0], seen[-1]) if seen else (None, None)
        out.append(info)
    return out


def detail_rows(dataset: Dataset, filters: Iterable[Filter], today: date, limit: int = 500) -> tuple[list[dict], int]:
    """As linhas por trás da visão (para conferir), já com valores prontos para JSON."""
    rows = apply_filters(dataset, filters, today)
    plain = [{k: _plain(v) for k, v in r.items()} for r in rows[:limit]]
    return plain, len(rows)


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(round(value, 4))
    if isinstance(value, date):
        return value.isoformat()
    return value
