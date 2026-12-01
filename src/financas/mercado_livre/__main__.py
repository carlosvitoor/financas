"""Roda só o assunto Mercado Livre: python -m financas.mercado_livre [--config caminho] [--porta 8768]

Sobe a tela de vendas e estoque, sem nenhum outro assunto. Útil para aprofundar um assunto
isolado e para provar que ele não depende dos outros.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from financas.app import create_app
from financas.mercado_livre.api import SPECS
from financas.settings import Settings

DEFAULT_PORT = 8768  # sistema completo 8765, Trabalho 8766, Gastos 8767: todos podem rodar juntos


def main() -> None:
    parser = argparse.ArgumentParser(prog="financas.mercado_livre", description="Só o assunto Mercado Livre")
    parser.add_argument("--config", type=Path, help="caminho do settings.json (padrão: config/settings.json)")
    parser.add_argument("--porta", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    settings = Settings.load(args.config)
    print(f"Mercado Livre em http://localhost:{args.porta}  (Ctrl+C para parar)")
    uvicorn.run(create_app(settings, modules=SPECS), host=settings.host, port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
