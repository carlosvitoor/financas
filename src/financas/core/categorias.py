"""Categorias em dois níveis (grupo -> categoria), as mesmas para a conta corrente e os cartões.

Cada categoria tem palavras-chave: um lançamento cujo nome casa com elas é classificado sozinho,
venha do extrato ou da fatura. Ex.: Locomoção -> Uber, 99, Metrô/ônibus/trem.
O padrão vem daqui; o que você cria ou acrescenta fica em data/categorias.json:

{
  "categorias": [{"nome": "Fornecedor", "grupo": "Negócios", "direcao": "saida", "palavras": []}],
  "palavras": {"Metrô, ônibus e trem": ["TOP"], "Aluguel": ["IMOBILIARIA EXEMPLO"]}
}

Nomes antigos (de antes dos grupos, ex.: "Transporte") continuam valendo: são traduzidos (LEGACY).
"""

from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

SAIDA, ENTRADA = "saida", "entrada"
UNCATEGORIZED = "Sem categoria"
OTHER_GROUP = "Outros"
_LOCK = threading.Lock()

# (grupo, categoria, direção, padrões regex sobre o nome em MAIÚSCULAS sem acento)
DEFAULT: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    # ---- saídas
    ("Moradia", "Aluguel", SAIDA, (r"QUINTO ?ANDAR", r"\bALUGUEL\b", r"LOCACAO")),
    ("Moradia", "Condomínio", SAIDA, (r"CONDOMIN",)),
    ("Moradia", "Luz", SAIDA, (r"ELETROPAULO", r"\bENEL\b", r"\bLIGHT\b", r"CEMIG", r"COPEL", r"CELESC", r"ENERGISA")),
    ("Moradia", "Água e gás", SAIDA, (r"SABESP", r"SANEAMENTO", r"COMGAS", r"NATURGY", r"ULTRAGAZ", r"LIQUIGAS")),
    ("Moradia", "Internet e telefone", SAIDA, (r"TELEFONICA", r"\bNET\b", r"INTERNET", r"FIBRA")),
    ("Moradia", "Celular", SAIDA, (r"\bCLARO\b", r"\bTIM\b", r"\bVIVO\b")),
    (
        "Moradia",
        "Casa e manutenção",
        SAIDA,
        (r"LEROY", r"TELHANORTE", r"C ?C ?ANDRADE", r"TOK ?STOK", r"ETNA", r"\bIKEA\b"),
    ),
    ("Locomoção", "Uber", SAIDA, (r"UBER(?! ?EATS)",)),
    ("Locomoção", "99", SAIDA, (r"^99$", r"^99 ?\*", r"^99 (?!FOOD)", r"99 ?POP", r"99 TECNOLOGIA")),
    (
        "Locomoção",
        "Metrô, ônibus e trem",
        SAIDA,
        (r"EMV METR", r"^METRO ?\*", r"AUTOPASS", r"SPTRANS", r"EMV CPTM", r"^CPTM", r"BILHETE UNICO", r"BUS SERVICOS"),
    ),
    (
        "Locomoção",
        "Combustível e estacionamento",
        SAIDA,
        (r"\bPOSTO\b", r"SHELL", r"IPIRANGA", r"PETROBRAS", r"ESTACIONA", r"SEM PARAR", r"VELOE", r"ZUL ?DIGITAL"),
    ),
    ("Locomoção", "Outros transportes", SAIDA, ()),
    (
        "Alimentação",
        "Mercado",
        SAIDA,
        (
            r"SUPERMERC",
            r"ATACAD",
            r"CARREFOUR",
            r"PAO DE ACUCAR",
            r"\bASSAI\b",
            r"HORTIFRUTI",
            r"\bDIA\b ?%",
            r"SONDA",
            r"HIROTA",
            r"EMPORIO",
        ),
    ),
    (
        "Alimentação",
        "Conveniência",
        SAIDA,
        (r"OXXO", r"BESTMARKET", r"LIVEMARKET", r"PICKNPAY", r"MERCADINHO", r"MINI ?MERCADO", r"\bAMPM\b", r"JK MINI"),
    ),
    (
        "Alimentação",
        "Delivery",
        SAIDA,
        (r"IFOOD", r"^IFD ?\*", r"99 ?FOOD", r"RAPPI", r"UBER ?EATS", r"AIQFOME", r"ZE DELIVERY"),
    ),
    (
        "Alimentação",
        "Bares e restaurantes",
        SAIDA,
        (
            r"\bBAR\b",
            r"RESTAUR",
            r"LANCH",
            r"^ZIG",
            r"PIZZ",
            r"BURGER",
            r"BURGUER",
            r"HAMBURG",
            r"LAMEN",
            r"SUSHI",
            r"\bCAFE\b",
            r"PADARIA",
            r"PRETZEL",
            r"MACCAFE",
            r"BEBIDAS",
            r"DRINKS",
            r"PERNIL",
            r"QUIOSQUE",
            r"FRANKS",
            r"ARCOS DOURADOS",
            r"MCDONALD",
            r"ACAI",
            r"DOCES",
            r"OUTBACK",
            r"BOTECO",
        ),
    ),
    ("Alimentação", "Outros (alimentação)", SAIDA, ()),
    ("Saúde", "Terapia", SAIDA, (r"PSICOLOG", r"TERAPIA", r"PSICOTERAP")),
    ("Saúde", "Farmácia", SAIDA, (r"\bRAIA", r"DROGA", r"FARMA", r"PANVEL", r"PAGUE MENOS")),
    ("Saúde", "Academia", SAIDA, (r"\bGYM\b", r"ACADEMIA", r"SMART ?FIT", r"WELLHUB", r"GYMPASS", r"TOTALPASS")),
    (
        "Saúde",
        "Consultas e plano",
        SAIDA,
        (r"UNIMED", r"\bAMIL\b", r"CLINICA", r"HOSPITAL", r"LABORAT", r"ODONTO", r"MEDIC"),
    ),
    ("Saúde", "Outros (saúde)", SAIDA, ()),
    (
        "Assinaturas",
        "Streaming e música",
        SAIDA,
        (
            r"SPOTIFY",
            r"NETFLIX",
            r"CRUNCHY",
            r"DISNEY",
            r"\bHBO\b",
            r"\bMAX ?COM",
            r"GLOBOPLAY",
            r"YOUTUBE",
            r"PRIME ?VIDEO",
            r"AMAZON ?PRIME",
            r"DEEZER",
            r"PARAMOUNT",
        ),
    ),
    (
        "Assinaturas",
        "Nuvem e apps",
        SAIDA,
        (r"GOOGLE ?\*? ?ONE", r"ICLOUD", r"APPLE ?\.? ?COM", r"OPENAI", r"CHATGPT", r"MICROSOFT"),
    ),
    ("Assinaturas", "Outras assinaturas", SAIDA, ()),
    (
        "Lazer",
        "Jogos e cartas",
        SAIDA,
        (
            r"EPIC ?GAME",
            r"STEAM",
            r"PLAYSTATION",
            r"XBOX",
            r"NINTENDO",
            r"POKEMON",
            r"GLADIATOR",
            r"CITADEL",
            r"COPAG",
            r"\bTCG\b",
        ),
    ),
    (
        "Lazer",
        "Eventos e ingressos",
        SAIDA,
        (r"INGRESS", r"SYMPLA", r"EVENTIM", r"CINEMA", r"CINEMARK", r"TEATRO", r"\bSHOW\b", r"PALMEIRAS"),
    ),
    ("Lazer", "Livros", SAIDA, (r"LEITURA", r"LIVRARIA", r"KINDLE")),
    ("Lazer", "Outros (lazer)", SAIDA, ()),
    (
        "Compras",
        "Roupas e acessórios",
        SAIDA,
        (
            r"RENNER",
            r"RIACHUELO",
            r"\bZARA\b",
            r"\bC ?& ?A\b",
            r"ADIDAS",
            r"\bNIKE\b",
            r"CENTAURO",
            r"SHEIN",
            r"SEPHORA",
        ),
    ),
    ("Compras", "Eletrônicos", SAIDA, (r"KABUM", r"IPLACE", r"FAST ?SHOP", r"SAMSUNG", r"N2G ?EXPORT")),
    (
        "Compras",
        "Compras online",
        SAIDA,
        (r"AMAZON(?! ?PRIME)", r"MERCADO ?LIVRE", r"MERCADOLIVRE", r"SHOPEE", r"ALIEXPRESS", r"MAGALU"),
    ),
    ("Compras", "Outras compras", SAIDA, ()),
    ("Pets", "Pets", SAIDA, (r"PETZ", r"COBASI", r"PETLOVE")),
    ("Fumo", "Fumo e tabacaria", SAIDA, (r"TABACARIA", r"SMOKE", r"HEADSHOP")),
    ("Educação", "Educação", SAIDA, (r"ESCOLA", r"FACULDADE", r"UDEMY", r"ALURA", r"CURSO")),
    (
        "Viagem",
        "Viagem",
        SAIDA,
        (
            r"AIRBNB",
            r"BOOKING",
            r"DECOLAR",
            r"\bLATAM\b",
            r"\bGOL\b",
            r"\bAZUL\b",
            r"HOTEL",
            r"BUSER",
            r"CLICKBUS",
            r"HOSTEL",
        ),
    ),
    ("Serviços", "Correios e entregas", SAIDA, (r"CORREIOS", r"LOGGI", r"JADLOG", r"PEX TA ENTREGUE", r"LOGISTICA")),
    ("Serviços", "Outros serviços", SAIDA, ()),
    ("Pessoas", "Pix para pessoas", SAIDA, ()),
    (
        "Apostas",
        "Apostas",
        SAIDA,
        (r"KAIZEN", r"BETANO", r"BET365", r"SPORTINGBET", r"ESTRELABET", r"\bBLAZE\b", r"PIXBET"),
    ),
    ("Dívidas e taxas", "Empréstimos", SAIDA, (r"CONSIGNADO", r"EMPRESTIMO")),
    ("Dívidas e taxas", "Consórcio", SAIDA, (r"CONSORCIO", r"^PAGAMENTO DE CONS\b")),
    ("Dívidas e taxas", "IOF e taxas", SAIDA, (r"\bIOF\b", r"TARIFA", r"ANUIDADE", r"JUROS")),
    ("Dívidas e taxas", "Impostos", SAIDA, (r"IMPOSTO", r"DARF", r"\bIPVA\b", r"\bIPTU\b")),
    ("Cartões", "Fatura de outro cartão", SAIDA, ()),
    ("Sem categoria", UNCATEGORIZED, SAIDA, ()),
    # ---- entradas
    ("Família", "Ajuda da família", ENTRADA, ()),
    ("Investimentos", "Rendimentos", ENTRADA, (r"RENDIMENTO", r"REND PAGO")),
    ("Governo", "Restituição de IR", ENTRADA, (r"RECEITA FEDERAL",)),
    ("Seguros", "Seguros e previdência", ENTRADA, (r"SEGURO", r"PREVIDENCIA")),
    (
        "Apostas",
        "Prêmios de apostas",
        ENTRADA,
        (r"KAIZEN", r"BETANO", r"BET365", r"SPORTINGBET", r"ESTRELABET", r"\bBLAZE\b", r"PIXBET"),
    ),
    ("Outras entradas", "Pix recebido", ENTRADA, ()),
    ("Outras entradas", "Estornos", ENTRADA, ()),
    ("Outras entradas", "Outras entradas", ENTRADA, ()),
)

# nomes de antes dos grupos -> categoria atual (por direção quando o mesmo nome existe nas duas)
LEGACY = {
    "Transporte": "Outros transportes",
    "Alimentação": "Outros (alimentação)",
    "Lazer": "Outros (lazer)",
    "Compras": "Outras compras",
    "Saúde": "Outros (saúde)",
    "Casa": "Casa e manutenção",
    "Serviços": "Outros serviços",
    "Assinaturas": "Outras assinaturas",
    "Moradia": "Aluguel",
    "Contas da casa": "Luz",
    "Fumo": "Fumo e tabacaria",
    "Viagem": "Viagem",
    "Educação": "Educação",
    "Pets": "Pets",
    "IOF": "IOF e taxas",
}
LEGACY_IN = {"Apostas": "Prêmios de apostas"}
# categoria do banco (fatura Itaú) -> categoria; "outros"/"diversos" não dizem nada
BANK = {
    "supermercado": "Mercado",
    "alimentação": "Outros (alimentação)",
    "restaurante": "Bares e restaurantes",
    "transporte": "Outros transportes",
    "veículos": "Combustível e estacionamento",
    "lazer": "Outros (lazer)",
    "hobby": "Outros (lazer)",
    "turismo e entretenimento": "Outros (lazer)",
    "viagem": "Viagem",
    "vestuário": "Roupas e acessórios",
    "eletronicos": "Eletrônicos",
    "eletrônicos": "Eletrônicos",
    "beleza": "Outras compras",
    "casa": "Casa e manutenção",
    "pet": "Pets",
    "saúde": "Outros (saúde)",
    "farmácia": "Farmácia",
    "educação": "Educação",
    "serviços": "Outros serviços",
    "IOF": "IOF e taxas",
    "iof": "IOF e taxas",
}


def plain(text: str) -> str:
    """MAIÚSCULAS sem acento: o que os padrões comparam."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()


@dataclass(frozen=True)
class Category:
    name: str
    group: str
    direction: str
    patterns: tuple[str, ...] = ()
    words: tuple[str, ...] = ()  # palavras-chave suas (texto simples, sem regex)
    custom: bool = False  # criada por você


@dataclass
class Taxonomy:
    categories: dict[tuple[str, str], Category] = field(default_factory=dict)  # (direção, nome) -> categoria
    path: Path | None = None

    # ---- carregar e salvar -------------------------------------------------------------

    @classmethod
    def load(cls, path: Path | None = None) -> Taxonomy:
        tax = cls(path=path)
        user = cls._read(path)
        words = {k: tuple(v) for k, v in user.get("palavras", {}).items()}
        for group, name, direction, patterns in DEFAULT:
            tax.categories[(direction, name)] = Category(name, group, direction, patterns, words.get(name, ()))
        for c in user.get("categorias", []):
            direction = c.get("direcao", SAIDA)
            name = c["nome"]
            base = tax.categories.get((direction, name))
            tax.categories[(direction, name)] = Category(
                name,
                c.get("grupo") or (base.group if base else OTHER_GROUP),
                direction,
                base.patterns if base else (),
                tuple(c.get("palavras", [])) or words.get(name, ()),
                custom=base is None,
            )
        return tax

    @staticmethod
    def _read(path: Path | None) -> dict:
        if path is None or not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def _write(self, data: dict) -> None:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, self.path)

    def save_category(self, name: str, group: str, direction: str, words: list[str] | None = None) -> None:
        """Cria (ou muda de grupo / de palavras) uma categoria."""
        with _LOCK:
            data = self._read(self.path)
            cats = [
                c
                for c in data.get("categorias", [])
                if not (c["nome"] == name and c.get("direcao", SAIDA) == direction)
            ]
            entry = {"nome": name, "grupo": group, "direcao": direction}
            if words is not None:
                entry["palavras"] = [w for w in (" ".join(w.split()) for w in words) if w]
            cats.append(entry)
            data["categorias"] = sorted(cats, key=lambda c: (c.get("direcao", SAIDA), c.get("grupo", ""), c["nome"]))
            self._write(data)
        self.categories = Taxonomy.load(self.path).categories

    def rename_category(self, old: str, new: str, direction: str = SAIDA) -> None:
        """Renomeia uma categoria criada por você (grupo e palavras continuam). Quem usa o nome antigo
        (suas regras de cartão e conta) precisa ser atualizado por quem chama."""
        with _LOCK:
            data = self._read(self.path)
            for c in data.get("categorias", []):
                if c["nome"] == old and c.get("direcao", SAIDA) == direction:
                    c["nome"] = new
            words = data.get("palavras", {})
            if old in words:
                words[new] = words.pop(old)
            self._write(data)
        self.categories = Taxonomy.load(self.path).categories

    def remove_category(self, name: str, direction: str = SAIDA) -> None:
        """Apaga uma categoria criada por você (e as palavras dela). As do sistema não somem."""
        with _LOCK:
            data = self._read(self.path)
            data["categorias"] = [
                c
                for c in data.get("categorias", [])
                if not (c["nome"] == name and c.get("direcao", SAIDA) == direction)
            ]
            data.get("palavras", {}).pop(name, None)
            self._write(data)
        self.categories = Taxonomy.load(self.path).categories

    def set_words(self, name: str, words: list[str]) -> None:
        with _LOCK:
            data = self._read(self.path)
            clean = [w for w in (" ".join(w.split()) for w in words) if w]
            data.setdefault("palavras", {})[name] = clean
            for c in data.get("categorias", []):
                if c["nome"] == name:
                    c["palavras"] = clean
            self._write(data)
        self.categories = Taxonomy.load(self.path).categories

    # ---- consultar ---------------------------------------------------------------------

    def resolve(self, name: str | None, direction: str = SAIDA) -> str | None:
        """Nome atual de uma categoria (traduz os nomes antigos)."""
        if not name:
            return name
        if (direction, name) in self.categories:
            return name
        legacy = (LEGACY_IN if direction == ENTRADA else {}).get(name) or LEGACY.get(name)
        if legacy and (direction, legacy) in self.categories:
            return legacy
        return name

    def group(self, name: str, direction: str = SAIDA) -> str:
        c = self.categories.get((direction, self.resolve(name, direction) or "")) or self.categories.get(
            (ENTRADA if direction == SAIDA else SAIDA, name)
        )
        return c.group if c else (name if name == UNCATEGORIZED else OTHER_GROUP)

    def from_bank(self, bank_category: str | None) -> str | None:
        return BANK.get(bank_category) if bank_category else None

    def match(self, text: str, direction: str = SAIDA) -> str | None:
        """Categoria cujas palavras (suas, primeiro) ou padrões casam com o nome do lançamento."""
        target = plain(" ".join(text.split()))
        cats = [c for (d, _), c in self.categories.items() if d == direction]
        for c in cats:  # palavras suas valem mais que o padrão do sistema (palavra inteira: "TOP" não casa "LAPTOP")
            if any(re.search(rf"(?<![A-Z0-9]){re.escape(plain(w))}(?![A-Z0-9])", target) for w in c.words if w.strip()):
                return c.name
        for c in cats:
            if any(re.search(p, target) for p in c.patterns):
                return c.name
        return None

    def options(self, direction: str) -> list[tuple[str, list[str]]]:
        """[(grupo, [categorias])] na ordem de exibição."""
        groups: dict[str, list[str]] = {}
        for (d, _), c in self.categories.items():
            if d == direction:
                groups.setdefault(c.group, []).append(c.name)
        return list(groups.items())
