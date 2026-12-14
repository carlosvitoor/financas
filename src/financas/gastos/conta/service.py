"""O que a conta grava: suas regras de categoria e extratos novos (com a mensagem para a tela).

A leitura da conta classificada é `load_account` (analysis.py). A tela Conta corrente mora em analise/conta,
porque separa o que já é de outras telas (fixas, Revenda, Mercado Livre); ela chama estas funções.
"""

from __future__ import annotations

from financas.core.errors import InvalidFileError
from financas.gastos.conta.classify import ENTRADA, IGNORE, SAIDA
from financas.gastos.conta.sources import account_source, rules

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def set_account_rule(ctx, key: str, direction: str, category: str | None) -> str:
    """Categoria para a contraparte (vale para os próximos lançamentos dela). Devolve a mensagem."""
    if direction not in (ENTRADA, SAIDA):
        raise InvalidFileError("Direção inválida.")
    name = " ".join((category or "").split())
    rules(ctx).save(direction, key, name or None)
    if not name:
        return "Voltou para a classificação automática."
    return "Não entra mais na conta." if name == IGNORE else f"Categoria salva: {name}."


def add_account_statement(ctx, content: bytes) -> str:
    """Guarda o PDF do extrato (o mais novo do mesmo período vence). Devolve a mensagem."""
    if not content:
        raise InvalidFileError("Arquivo vazio.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise InvalidFileError("Arquivo grande demais (máximo 20 MB).")
    statement, replaced = account_source(ctx).add(content)
    period = f"{statement.start:%d/%m/%Y} a {statement.end:%d/%m/%Y}"
    action = "substituiu o anterior" if replaced else "adicionado"
    checked = "sim" if not statement.problems else "não, veja os avisos"
    return f"Extrato de {period} {action} ({statement.file_name}). Saldos conferidos: {checked}."
