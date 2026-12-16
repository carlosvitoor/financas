"""Fábrica da aplicação FastAPI."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from financas import __version__
from financas.api import system
from financas.context import AppContext
from financas.core.errors import AppError
from financas.core.modules import ModuleSpec
from financas.core.snapshot import VersionedCache, data_version, reading, watched_paths
from financas.settings import PROJECT_ROOT, Settings
from financas.telas import MODULES

WEB_DIR = PROJECT_ROOT / "web"


def versioned_index(web_dir: Path) -> str:
    """index.html com cada JS/CSS num endereço que carrega a versão do arquivo (?v=...).

    Um mapa de importação (importmap) troca "/assets/js/core/api.js" por "/assets/js/core/api.js?v=<versão>"
    em todo import, inclusive os relativos e o import() das telas. Arquivo mudou = endereço novo: o navegador
    nunca usa uma cópia velha guardada, nem mistura um script novo com um velho.
    """

    def url(path: Path) -> str:
        st = path.stat()
        tag = hashlib.sha1(f"{st.st_mtime_ns}|{st.st_size}".encode(), usedforsecurity=False).hexdigest()[:10]
        return f"/{path.relative_to(web_dir).as_posix()}?v={tag}"

    scripts = {}
    for path in sorted(web_dir.rglob("*.js")):
        rel = path.relative_to(web_dir).as_posix()
        public = f"/{rel}"
        if not rel.startswith(("assets/", "telas/")):
            continue
        scripts[public] = url(path)
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    importmap = f'<script type="importmap">{json.dumps({"imports": scripts})}</script>'
    html = html.replace("</head>", importmap + "\n</head>", 1)
    for public, versioned in scripts.items():
        html = html.replace(f'src="{public}"', f'src="{versioned}"')
    for css in sorted(web_dir.rglob("*.css")):
        public = f"/{css.relative_to(web_dir).as_posix()}"
        html = html.replace(f'href="{public}"', f'href="{url(css)}"')
    return html


def create_app(
    settings: Settings | None = None, web_dir: Path = WEB_DIR, modules: Sequence[ModuleSpec] = MODULES
) -> FastAPI:
    """Monta o sistema com as telas pedidas (por padrão, todas; um assunto pode subir só as dele)."""
    settings = settings or Settings.load()
    app = FastAPI(title="Finanças", version=__version__)
    app.state.ctx = AppContext.build(settings)
    app.state.modules = tuple(modules)

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content={"error": {"code": exc.code, "message": exc.message}})

    responses = VersionedCache()
    app.state.responses = responses

    @app.middleware("http")
    async def cache_and_freshness(request: Request, call_next):
        """GET /api/...: a mesma pergunta com os mesmos dados (e no mesmo dia) devolve a resposta já calculada.
        Telas e scripts: o navegador sempre confere se mudaram (sem isso, um JS novo convive com um velho)."""
        path = request.url.path
        if request.method != "GET" or not path.startswith("/api/"):
            response = await call_next(request)
            if path.startswith(("/assets/", "/telas/")):
                response.headers["Cache-Control"] = "no-cache"
            return response
        version = await run_in_threadpool(data_version, watched_paths(app.state.ctx.fresh().settings))
        key = str(request.url.include_query_params())
        hit = responses.get(version, key)
        if hit is not None:
            body, media_type = hit
            return Response(body, media_type=media_type, headers={"X-Cache": "hit"})
        with reading(version):
            response = await call_next(request)
        if response.status_code != 200 or not response.headers.get("content-type", "").startswith("application/json"):
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])
        responses.put(version, key, (body, response.headers["content-type"]))
        headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
        return Response(body, status_code=200, headers=headers)

    app.include_router(system.router)
    for module in app.state.modules:
        app.include_router(module.router)

    if web_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=web_dir / "assets"), name="assets")
        app.mount("/telas", StaticFiles(directory=web_dir / "telas"), name="telas")

        @app.get("/", include_in_schema=False)
        def index() -> HTMLResponse:
            return HTMLResponse(versioned_index(web_dir), headers={"Cache-Control": "no-store"})

    return app
