"""Erros de aplicação com código estável e status HTTP associado."""

from __future__ import annotations


class AppError(Exception):
    """Base para erros esperados, que viram resposta JSON padronizada."""

    code = "app_error"
    http_status = 500

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class SourceUnavailableError(AppError):
    """Pasta de dados inexistente ou sem acesso."""

    code = "source_unavailable"
    http_status = 503


class InvalidFileError(AppError):
    """Arquivo enviado que não pôde ser aceito (vazio, grande demais ou de outro tipo)."""

    code = "invalid_file"
    http_status = 422


class MissingDataError(AppError):
    """Existem fontes, mas faltam dados para calcular."""

    code = "missing_data"
    http_status = 422
