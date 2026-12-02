"""Teste de fumaça das telas: sobe o sistema com dados fictícios e abre cada tela num Chrome sem janela.

Reprova se alguma tela lançar erro de JavaScript ou não terminar de desenhar. Telas sem dados podem
mostrar um aviso ("coloque o espelho de ponto..."): isso é comportamento esperado, não falha.

Uso: python scripts/fumaca_telas.py [--telas <pasta web>]   (procura o Chrome sozinho; ou defina CHROME=<caminho>)
--telas: abre as telas de outra pasta, por exemplo o artefato empacotado pela esteira.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import uvicorn
from openpyxl import Workbook

from financas.app import create_app
from financas.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
WEEKDAY_NAMES = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
WORKDAYS_OF_SAMPLE = 30


def find_chrome() -> str:
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        if found := shutil.which(name):
            return found
    for path in CHROME_CANDIDATES:
        if Path(path).exists():
            return path
    raise SystemExit("Chrome não encontrado: defina a variável CHROME com o caminho do navegador.")


def write_sample_timesheet(folder: Path) -> None:
    """Espelho de ponto fictício: 30 dias úteis de 9h, o bastante para as telas de trabalho terem números."""
    book = Workbook()
    sheet = book.active
    sheet.append([None, "Data", None, "Dia", "Entrada", "Saída", "Entrada", "Saída"])
    day, written = date.today() - timedelta(days=45), 0
    while written < WORKDAYS_OF_SAMPLE:
        if day.weekday() < 5:  # noqa: PLR2004 - segunda a sexta
            stamp = datetime(day.year, day.month, day.day)
            sheet.append([None, stamp, None, WEEKDAY_NAMES[day.weekday()], "09:00", "12:00", "13:00", "19:00"])
            written += 1
        day += timedelta(days=1)
    book.save(folder / "ponto-ficticio.xlsx")


def write_sample_resale(folder: Path) -> None:
    """Revenda fictícia: um pedido e duas vendas, para a tela desenhar números, gráfico e tabelas."""
    today = date.today()
    data = {
        "proximo_id": 4,
        "pedidos": [
            {
                "id": 1,
                "data": (today - timedelta(days=40)).isoformat(),
                "fornecedor": "Loja Exemplo",
                "produto": "Chaveiro 3D",
                "quantidade": 10,
                "custo_unitario": "6.00",
                "frete": "20.00",
            },
        ],
        "vendas": [
            {
                "id": 2,
                "data": (today - timedelta(days=35)).isoformat(),
                "cliente": "Ana Exemplo",
                "produto": "Chaveiro 3D",
                "quantidade": 2,
                "preco_unitario": "15.00",
                "frete": "10.00",
            },
            {
                "id": 3,
                "data": today.isoformat(),
                "cliente": "Bruno Exemplo",
                "produto": "Chaveiro 3D",
                "quantidade": 1,
                "preco_unitario": "12.00",
                "frete": "10.00",
            },
        ],
    }
    (folder / "revenda.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def sample_settings(workdir: Path) -> Settings:
    folders = {
        name: workdir / name
        for name in ("ponto", "holerites", "processado", "mercado-livre", "cartoes", "conta", "revenda")
    }
    for folder in folders.values():
        folder.mkdir(parents=True)
    write_sample_timesheet(folders["ponto"])
    write_sample_resale(folders["revenda"])
    config = workdir / "settings.json"
    sources = {
        "timesheets": folders["ponto"],
        "payslips": folders["holerites"],
        "processed": folders["processado"],
        "mercado_livre": folders["mercado-livre"],
        "cartoes": folders["cartoes"],
        "conta": folders["conta"],
        "revenda": folders["revenda"],
    }
    config.write_text(
        json.dumps(
            {
                "sources": {key: str(path) for key, path in sources.items()},
                "payroll": {"salary": "8500", "dsr_pct": "20", "ir_pct": "27.5"},
                "open_browser": False,
            }
        ),
        encoding="utf-8",
    )
    return Settings.load(config)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def start_server(settings: Settings, port: int, web_dir: Path | None) -> uvicorn.Server:
    app = create_app(settings, web_dir=web_dir) if web_dir else create_app(settings)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            return server
        time.sleep(0.1)
    raise SystemExit("o servidor não subiu")


def main() -> int:
    parser = argparse.ArgumentParser(description="Abre cada tela num Chrome sem janela.")
    parser.add_argument("--telas", type=Path, help="pasta com as telas (padrão: web/ do projeto)")
    web_dir = parser.parse_args().telas
    chrome = find_chrome()
    with tempfile.TemporaryDirectory(prefix="fumaca-dados-") as workdir:
        settings = sample_settings(Path(workdir))
        port = free_port()
        server = start_server(settings, port, web_dir)
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/api/modules", timeout=30) as response:  # noqa: S310 - servidor local
            screens = [module["id"] for module in json.load(response)]
        node = shutil.which("node") or "node"
        result = subprocess.run([node, str(ROOT / "scripts" / "fumaca_telas.mjs"), chrome, base, *screens], check=False)  # noqa: S603
        server.should_exit = True
        return result.returncode


if __name__ == "__main__":
    sys.exit(main())
