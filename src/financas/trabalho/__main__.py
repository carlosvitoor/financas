"""Roda só o assunto Trabalho: python -m financas.trabalho [--config caminho] [--porta 8766]

Sobe as telas de Salário, Banco de horas e FGTS, sem nenhum outro assunto. Útil para aprofundar
um assunto isolado e para provar que ele não depende dos outros.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from financas.app import create_app
from financas.settings import Settings
from financas.trabalho.api import SPECS

DEFAULT_PORT = 8766  # o sistema completo usa a 8765: os dois podem rodar juntos


def main() -> None:
    parser = argparse.ArgumentParser(prog="financas.trabalho", description="Só o assunto Trabalho")
    parser.add_argument("--config", type=Path, help="caminho do settings.json (padrão: config/settings.json)")
    parser.add_argument("--porta", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    settings = Settings.load(args.config)
    print(f"Trabalho em http://localhost:{args.porta}  (Ctrl+C para parar)")
    uvicorn.run(create_app(settings, modules=SPECS), host=settings.host, port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
