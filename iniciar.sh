#!/bin/sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
# Só reinstala quando as dependências mudam (pyproject.toml): economiza alguns segundos a cada abertura.
cmp -s pyproject.toml .venv/pyproject.instalado || { python -m pip install --only-binary=:all: -e . --quiet && cp pyproject.toml .venv/pyproject.instalado; }
python -m financas
