"""Categorias de gasto: as do banco viram uma lista estável, e você corrige por estabelecimento.

A regra do usuário vale para o estabelecimento inteiro (todas as compras, passadas e futuras).
Fica em data/cartoes/categorias.json.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

UNCATEGORIZED = "Sem categoria"
DEFAULT_CATEGORIES = (
    "Alimentação",
    "Transporte",
    "Lazer",
    "Compras",
    "Serviços",
    "Assinaturas",
    "Saúde",
    "Educação",
    "Viagem",
    "Casa",
    "Pets",
    "IOF e taxas",
)
# Categoria do banco -> nossa. "outros"/"diversos" não dizem nada: ficam para você categorizar.
# O formato antigo do Itaú diz "alimentação"; o novo separa supermercado e restaurante.
# Juntamos as três para os meses serem comparáveis (dá para separar por estabelecimento).
BANK_MAP = {
    "supermercado": "Alimentação",
    "alimentação": "Alimentação",
    "restaurante": "Alimentação",
    "transporte": "Transporte",
    "veículos": "Transporte",
    "lazer": "Lazer",
    "hobby": "Lazer",
    "turismo e entretenimento": "Lazer",
    "viagem": "Viagem",
    "vestuário": "Compras",
    "eletronicos": "Compras",
    "eletrônicos": "Compras",
    "beleza": "Compras",
    "casa": "Casa",
    "pet": "Pets",
    "saúde": "Saúde",
    "farmácia": "Saúde",
    "educação": "Educação",
    "serviços": "Serviços",
    "IOF": "IOF e taxas",
    "iof": "IOF e taxas",
}
_LOCK = threading.Lock()


def from_bank(bank_category: str | None) -> str | None:
    return BANK_MAP.get(bank_category) if bank_category else None


class CategoryStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> dict[str, str]:
        """estabelecimento -> categoria escolhida por você."""
        if not self._path.exists():
            return {}
        data = json.loads(self._path.read_text(encoding="utf-8"))
        return dict(data.get("merchants", {}))

    def custom(self) -> list[str]:
        """Categorias que você criou além das padrão."""
        return sorted({c for c in self.load().values() if c not in DEFAULT_CATEGORIES and c != UNCATEGORIZED})

    def save(self, merchant: str, category: str | None) -> None:
        """Grava (ou remove, com None) a categoria de um estabelecimento, de forma atômica."""
        with _LOCK:
            rules = self.load()
            if category:
                rules[merchant] = category
            else:
                rules.pop(merchant, None)
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_suffix(".tmp")
            temp.write_text(
                json.dumps({"merchants": dict(sorted(rules.items()))}, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            os.replace(temp, self._path)


# Quando o banco não diz a categoria (o Nubank nunca diz), o nome do estabelecimento ajuda.
KEYWORD_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("Transporte", r"\bUBER\b|^99\b|^99\*|\bMETR[OÔ]\b|EMV METR|AUTOPASS|\bPOSTO\b|ESTACIONA|SEM PARAR|VELOE"),
    (
        "Alimentação",
        r"IFOOD|^IFD\*|99FOOD|OXXO|BESTMARKET|LIVEMARKET|PICKNPAY|MERCADINHO|MINI MERCADO|SUPERMERC|ATACAD|PADARIA|"
        r"LANCH|\bBAR\b|RESTAUR|PIZZ|BURGER|HAMBURG|PRETZEL|MACCAFE|HIROTA|BEBIDAS|DRINKS|PERNIL|QUIOSQUE|FRANKS|"
        r"ARCOS DOURADOS|MCDONALD|BURGUER|SUSHI|LAMEN|ACAI|AÇAÍ|CAFE\b|CAFÉ|DOCES|EMPORIO|EMPÓRIO|HORTIFRUTI|ZIG\*",
    ),
    ("Lazer", r"CINEMA|CINEMARK|INGRESSO|SYMPLA|EVENTIM|STEAM|PLAYSTATION|XBOX|NINTENDO|LEITURA|LIVRARIA"),
    ("Saúde", r"\bRAIA|DROGA|FARMA|PANVEL|PAGUE MENOS|HOSPITAL|CLINICA|CLÍNICA|LABORAT"),
    ("Pets", r"PETZ|COBASI|PETLOVE"),
    (
        "Compras",
        r"AMAZON|MERCADOLIVRE|MERCADO LIVRE|SHOPEE|SHEIN|MAGALU|ALIEXPRESS|KABUM|CASES|RENNER|RIACHUELO|C&A|ZARA",
    ),
)


def from_keywords(description: str) -> str | None:
    import re

    text = description.upper()
    return next((category for category, pattern in KEYWORD_CATEGORIES if re.search(pattern, text)), None)
