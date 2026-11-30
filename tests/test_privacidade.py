"""A checagem que impede dados pessoais de chegarem ao repositório público."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verificar_privacidade.py"
_spec = importlib.util.spec_from_file_location("verificar_privacidade", SCRIPT)
privacy = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = privacy  # @dataclass procura o módulo aqui
_spec.loader.exec_module(privacy)


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ('cpf = "123.456.789-09"', "parece CPF"),
        ('cnpj = "12.345.678/0001-90"', "parece CNPJ"),
        ('cartao = "5555 4444 3333 2222"', "parece número de cartão"),
        ('contato = "fulano@gmail.com"', "e-mail pessoal"),
    ],
)
def test_detects_personal_documents(line, reason):
    findings = privacy.check_content("exemplo.py", line, terms=[])
    assert [f.reason for f in findings] == [reason]


def test_detects_private_terms_ignoring_case_and_accents():
    findings = privacy.check_content("exemplo.py", "titular = 'JOAO DA SILVA'", terms=["João da Silva"])
    assert [f.reason for f in findings] == ['termo pessoal "João da Silva"']


@pytest.mark.parametrize(
    "line",
    [
        '"ANA EXEMPLO COSTA@280.00": "Outras entradas"',  # regra por valor, não e-mail
        "Co-Authored-By: Claude <noreply@anthropic.com>",
        "autor: 123+fulano@users.noreply.github.com",
        'cartao = "5555.XXXX.XXXX.9999"',  # número mascarado
    ],
)
def test_does_not_flag_fictitious_or_allowed_values(line):
    assert privacy.check_content("exemplo.py", line, terms=[]) == []


@pytest.mark.parametrize(
    "path", ["data/conta/regras.json", "config/settings.json", "tests/fatura.pdf", "x/planilha.XLSX"]
)
def test_blocks_data_files_and_private_folders(path):
    assert privacy.check_path(path)


def test_allows_code_and_example_config():
    assert privacy.check_path("src/financas/app.py") == []
    assert privacy.check_path("config/settings.exemplo.json") == []
