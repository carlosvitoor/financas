"""Ponto de entrada: python -m financas"""

from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

import uvicorn

from financas.app import create_app
from financas.core import warmup
from financas.settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(prog="financas", description="Sistema local de controle financeiro pessoal")
    parser.add_argument("--config", type=Path, help="caminho do settings.json (padrão: config/settings.json)")
    args = parser.parse_args()

    settings = Settings.load(args.config)
    url = f"http://localhost:{settings.port}"
    if settings.open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    warmup.start(settings, f"http://127.0.0.1:{settings.port}")  # calcula as telas antes de você clicar
    print(f"Finanças em {url}  (Ctrl+C para parar)")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
