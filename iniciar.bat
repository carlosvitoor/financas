@echo off
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\activate
rem Só reinstala quando as dependências mudam (pyproject.toml): economiza alguns segundos a cada abertura.
fc /b pyproject.toml .venv\pyproject.instalado >nul 2>&1 || (
  python -m pip install --only-binary :all: -e . --quiet && copy /y pyproject.toml .venv\pyproject.instalado >nul
)
python -m financas
pause
