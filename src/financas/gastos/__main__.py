"""Roda só o assunto Gastos: python -m financas.gastos [--config caminho] [--porta 8767]

Sobe as telas de Conta corrente, Cartões, Categorias e Despesas fixas, sem nenhum outro assunto.
Útil para aprofundar um assunto isolado e para provar que ele não depende dos outros.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from financas.app import create_app
from financas.gastos.api import SPECS
from financas.settings import Settings

DEFAULT_PORT = 8767  # o sistema completo usa a 8765 e Trabalho a 8766: todos podem rodar juntos


def main() -> None:
    parser = argparse.ArgumentParser(prog="financas.gastos", description="Só o assunto Gastos")
    parser.add_argument("--config", type=Path, help="caminho do settings.json (padrão: config/settings.json)")
    parser.add_argument("--porta", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    settings = Settings.load(args.config)
    print(f"Gastos em http://localhost:{args.porta}  (Ctrl+C para parar)")
    uvicorn.run(create_app(settings, modules=SPECS), host=settings.host, port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
