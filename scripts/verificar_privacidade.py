"""Barra dados pessoais antes que cheguem ao repositório (que é público).

Confere os arquivos versionados (ou só os que vão no próximo commit, com --staged):
- nenhum arquivo de dados (.pdf, .xlsx, .csv...) nem nada de data/ ou config/settings.json;
- nenhum texto com formato de CPF, CNPJ, número de cartão ou e-mail pessoal;
- nenhum termo da sua lista pessoal em data/termos-privados.txt (um por linha). Essa lista fica
  só no seu computador: publicá-la seria publicar exatamente o que ela protege.

Uso: python scripts/verificar_privacidade.py [--staged]
Sai com código 1 e lista os problemas quando encontra algo.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_TERMS_FILE = ROOT / "data" / "termos-privados.txt"

DATA_EXTENSIONS = {".pdf", ".xlsx", ".xls", ".csv", ".ofx", ".pkl", ".db", ".sqlite"}
PRIVATE_PATHS = ("data/", "config/settings.json")
ALLOWED_EMAIL_DOMAINS = ("anthropic.com", "users.noreply.github.com", "example.com")
# a própria checagem e o teste dela têm exemplos com formato de documento: são os padrões, não dados
CHECKER_FILES = {"scripts/verificar_privacidade.py", "tests/sistema/test_privacidade.py"}

PERSONAL_PATTERNS = {
    "CPF": re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
    "CNPJ": re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"),
    "número de cartão": re.compile(r"\b(?:\d{4}[ .-]){3}\d{4}\b"),
}
EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@((?:[\w-]+\.)+[A-Za-z]{2,})\b")  # domínio de verdade, não "NOME@280.00"


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    reason: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.reason}" if self.line else f"{self.path}: {self.reason}"


def tracked_files(staged_only: bool) -> list[str]:
    command = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged_only else ["git", "ls-files"]
    output = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True).stdout  # noqa: S603
    return [name for name in output.splitlines() if name]


def private_terms() -> list[str]:
    if not PRIVATE_TERMS_FILE.exists():
        return []
    lines = PRIVATE_TERMS_FILE.read_text(encoding="utf-8").splitlines()
    return [term.strip() for term in lines if term.strip() and not term.startswith("#")]


def comparable(text: str) -> str:
    """Sem acento e em minúsculas: extratos e faturas costumam vir sem acento ("JOAO" para "João")."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def check_path(path: str) -> list[Finding]:
    if path.startswith(PRIVATE_PATHS):
        return [Finding(path, 0, "arquivo da pasta de dados ou de configuração pessoal")]
    if Path(path).suffix.lower() in DATA_EXTENSIONS:
        return [Finding(path, 0, "arquivo de dados (use dados fictícios gerados no próprio teste)")]
    return []


def check_content(path: str, text: str, terms: list[str]) -> list[Finding]:
    findings = []
    comparable_terms = [(term, comparable(term)) for term in terms]
    for number, line in enumerate(text.splitlines(), start=1):
        findings += [
            Finding(path, number, f"parece {kind}")
            for kind, pattern in PERSONAL_PATTERNS.items()
            if pattern.search(line)
        ]
        for match in EMAIL_PATTERN.finditer(line):
            if not match.group(1).lower().endswith(ALLOWED_EMAIL_DOMAINS):
                findings.append(Finding(path, number, "e-mail pessoal"))
        plain_line = comparable(line)
        findings += [
            Finding(path, number, f'termo pessoal "{term}"') for term, plain in comparable_terms if plain in plain_line
        ]
    return findings


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, FileNotFoundError):
        return None  # binário (imagem, fonte) ou apagado: só o caminho é conferido


def main(argv: list[str]) -> int:
    staged_only = "--staged" in argv
    terms = private_terms()
    findings: list[Finding] = []
    for path in tracked_files(staged_only):
        if path in CHECKER_FILES:
            continue
        findings += check_path(path)
        text = read_text(ROOT / path)
        if text is not None:
            findings += check_content(path, text, terms)
    if findings:
        print("Possível dado pessoal indo para o repositório público:")
        print("\n".join(f"  {finding}" for finding in findings))
        print("Troque por um valor fictício. Se for falso alarme, ajuste o texto para não parecer um dado real.")
        return 1
    scope = "no commit" if staged_only else "no repositório"
    extra = f", {len(terms)} termo(s) pessoal(is)" if terms else ""
    print(f"Privacidade ok {scope}: conferidos arquivos de dados, documentos e e-mails{extra}. Nada encontrado.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
