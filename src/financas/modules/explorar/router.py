from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from pydantic import Field as PydField

from financas.api.deps import get_context
from financas.context import AppContext
from financas.core.errors import AppError
from financas.modules.explorar.domain import EMPTY, Dimension, Filter, Measure, Query, QueryError
from financas.modules.explorar.service import ExplorarService
from financas.modules.explorar.store import ViewStore
from financas.modules.explorar.suggestions import SUGGESTIONS

router = APIRouter(prefix="/api/explorar", tags=["explorar"])


class InvalidQueryError(AppError):
    code = "invalid_query"
    http_status = 422


class NotFoundError(AppError):
    code = "not_found"
    http_status = 404


# -- formato da API -----------------------------------------------------------------------


class DimensionIn(BaseModel):
    field: str
    bucket: str | None = None


class MeasureIn(BaseModel):
    agg: str
    field: str | None = None
    field2: str | None = None


class FilterIn(BaseModel):
    field: str
    op: str
    value: Any = None


class QueryIn(BaseModel):
    measures: list[MeasureIn] = PydField(default_factory=list)
    group: DimensionIn | None = None
    split: DimensionIn | None = None
    filters: list[FilterIn] = PydField(default_factory=list)
    sort: Literal["key", "desc", "asc"] = "key"
    limit: int | None = PydField(default=None, ge=1, le=1000)


class ConsultaIn(BaseModel):
    dataset: str
    query: QueryIn


class LinhasIn(BaseModel):
    dataset: str
    filters: list[FilterIn] = PydField(default_factory=list)
    limit: int = PydField(default=300, ge=1, le=5000)


class ViewIn(BaseModel):
    id: str | None = None
    name: str = PydField(min_length=1, max_length=80)
    dataset: str
    chart: Literal["columns", "lines", "table"] = "columns"
    query: QueryIn


def get_service(ctx: AppContext = Depends(get_context)) -> ExplorarService:
    return ExplorarService(ctx, date.today())


def get_store(ctx: AppContext = Depends(get_context)) -> ViewStore:
    return ViewStore(ctx.settings.sources.processed / "visoes.json")


def _filters(items: list[FilterIn]) -> tuple[Filter, ...]:
    return tuple(Filter(f.field, f.op, f.value) for f in items if f.field)


def _query(q: QueryIn) -> Query:
    return Query(
        measures=tuple(Measure(m.agg, m.field or None, m.field2 or None) for m in q.measures),
        group=Dimension(q.group.field, q.group.bucket or None) if q.group and q.group.field else None,
        split=Dimension(q.split.field, q.split.bucket or None) if q.split and q.split.field else None,
        filters=_filters(q.filters),
        sort=q.sort,
        limit=q.limit,
    )


def _field_out(f) -> dict:
    return {"id": f.id, "label": f.label, "kind": f.kind, "hint": f.hint, "numeric": f.numeric}


# -- rotas -------------------------------------------------------------------------------


@router.get("/fontes")
def sources(service: ExplorarService = Depends(get_service)) -> list[dict]:
    return [
        {"id": s.id, "label": s.label, "description": s.description, "module": title} for s, title in service.specs()
    ]


@router.get("/fontes/{dataset_id}")
def source(dataset_id: str, service: ExplorarService = Depends(get_service)) -> dict:
    data, infos = service.fields(dataset_id)
    return {
        "id": dataset_id,
        "rows": len(data.rows),
        "notes": data.notes,
        "warnings": data.warnings,
        "fields": [{**_field_out(i.field), "values": i.values, "first": i.first, "last": i.last} for i in infos],
    }


@router.post("/consulta")
def consult(body: ConsultaIn, service: ExplorarService = Depends(get_service)) -> dict:
    try:
        result = service.query(body.dataset, _query(body.query))
    except QueryError as error:
        raise InvalidQueryError(str(error)) from error
    return {
        "measures": [{"label": m.label, "kind": m.kind} for m in result.measures],
        "group": {"kind": result.group_kind, "bucket": result.group_bucket} if result.group_kind else None,
        "split": {"kind": result.split_kind, "bucket": result.split_bucket} if result.split_kind else None,
        "groups": result.groups,
        "splits": result.splits,
        "cells": [
            {"group": g, "split": s if s != EMPTY or result.splits else None, "values": v}
            for (g, s), v in result.cells.items()
        ],
        "group_totals": [{"group": g, "values": v} for g, v in result.group_totals.items()],
        "split_totals": [{"split": s, "values": v} for s, v in result.split_totals.items()],
        "total": result.total,
        "row_count": result.row_count,
        "hidden_groups": result.hidden_groups,
    }


@router.post("/linhas")
def rows(body: LinhasIn, service: ExplorarService = Depends(get_service)) -> dict:
    try:
        data, items, total = service.rows(body.dataset, list(_filters(body.filters)), body.limit)
    except QueryError as error:
        raise InvalidQueryError(str(error)) from error
    return {"fields": [_field_out(f) for f in data.fields], "rows": items, "total": total}


@router.get("/visoes")
def views(store: ViewStore = Depends(get_store)) -> dict:
    return {"suggestions": SUGGESTIONS, "saved": store.load()}


@router.post("/visoes")
def save_view(body: ViewIn, store: ViewStore = Depends(get_store)) -> dict:
    return store.save(body.model_dump())


@router.delete("/visoes/{view_id}")
def delete_view(view_id: str, store: ViewStore = Depends(get_store)) -> dict:
    if not store.delete(view_id):
        raise NotFoundError("Visão não encontrada (talvez já tenha sido apagada).")
    return {"message": "Visão apagada."}
