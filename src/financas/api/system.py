"""Rotas do sistema: menu de módulos e estado das fontes de dados."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from financas.api.deps import get_context
from financas.context import AppContext

router = APIRouter(prefix="/api", tags=["sistema"])


class ModuleOut(BaseModel):
    id: str
    title: str
    group: str
    page: str  # script da tela: /telas/<assunto>/<id>/page.js
    menu: bool = True  # False: rota sem item no menu


class SourceOut(BaseModel):
    name: str
    path: str
    available: bool
    files: int


@router.get("/modules", response_model=list[ModuleOut])
def list_modules(request: Request) -> list[ModuleOut]:
    """As telas que este app serve (o sistema todo, ou só um assunto rodando sozinho)."""
    return [
        ModuleOut(id=m.id, title=m.title, group=m.group, page=m.page, menu=m.menu) for m in request.app.state.modules
    ]


@router.get("/sources", response_model=list[SourceOut])
def list_sources(ctx: AppContext = Depends(get_context)) -> list[SourceOut]:
    return [
        SourceOut(
            name=name,
            path=str(source.root),
            available=source.exists(),
            files=len(source.files()) if source.exists() else 0,
        )
        for name, source in ctx.sources.items()
    ]
