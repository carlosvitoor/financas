"""Roda só o assunto Revenda: python -m financas.revenda [--config caminho] [--porta 8769]

Sobe a tela de pedidos e vendas da revenda, sem nenhum outro assunto.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from financas.app import create_app
from financas.revenda.api import SPECS
from financas.settings import Settings

DEFAULT_PORT = 8769  # sistema completo 8765, Trabalho 8766, Gastos 8767, Mercado Livre 8768


def main() -> None:
    parser = argparse.ArgumentParser(prog="financas.revenda", description="Só o assunto Revenda")
    parser.add_argument("--config", type=Path, help="caminho do settings.json (padrão: config/settings.json)")
    parser.add_argument("--porta", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    settings = Settings.load(args.config)
    print(f"Revenda em http://localhost:{args.porta}  (Ctrl+C para parar)")
    uvicorn.run(create_app(settings, modules=SPECS), host=settings.host, port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
