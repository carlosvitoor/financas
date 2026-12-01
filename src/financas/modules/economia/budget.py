"""Necessidade x desejo e o orçamento para caber no salário (cálculo puro, sem ler arquivo nenhum)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from financas.core.preferences import DEFAULTS, Preferences

D = Decimal


# corte realista por categoria (fração do gasto de hoje) e o que fazer
CUTS: dict[str, tuple[Decimal, str]] = {
    "Uber": (D("0.30"), "Troque corridas curtas por metrô/ônibus (o TOP já está no seu dia a dia)."),
    "99": (D("0.30"), "Troque corridas curtas por metrô/ônibus."),
    "Delivery": (D("0.40"), "Limite a 1 ou 2 pedidos por semana; cozinhe em quantidade no fim de semana."),
    "Conveniência": (D("0.30"), "Uma compra de mercado por semana sai mais barata que várias na conveniência."),
    "Bares e restaurantes": (D("0.25"), "Defina um valor por semana para sair e acompanhe aqui."),
    "Compras online": (D("0.30"), "Espere 48h antes de comprar o que não é necessidade; tire o cartão salvo dos apps."),
    "Eletrônicos": (D("0.50"), "Compra grande: planeje e junte antes, em vez de comprar no impulso."),
    "Roupas e acessórios": (D("0.30"), "Defina um valor por mês para roupas."),
    "Outras compras": (D("0.30"), "Revise o que foi impulso."),
    "Jogos e cartas": (D("0.30"), "Defina um teto mensal para o hobby."),
    "Eventos e ingressos": (D("0.25"), "Escolha os eventos que valem mais a pena no mês."),
    "Livros": (D("0.20"), "Biblioteca, sebo ou e-book saem mais baratos."),
    "Outros (lazer)": (D("0.25"), "Defina um teto mensal para lazer."),
    "Viagem": (D("0.20"), "Planeje com antecedência e guarde um pouco por mês para a próxima."),
    "Apostas": (D("1.00"), "Aposta devolve menos do que entra; parar libera esse dinheiro todo."),
    "Streaming e música": (D("0.30"), "Mantenha um ou dois streamings e alterne ao longo do ano."),
    "Nuvem e apps": (D("0.30"), "Cancele o que não usou no último mês."),
    "Outras assinaturas": (D("0.30"), "Cancele o que não usou no último mês."),
    "IOF e taxas": (D("1.00"), "Pague a fatura inteira e evite usar o limite da conta: IOF e juros somem."),
    "Fumo e tabacaria": (D("0.20"), "Um teto semanal ajuda a reduzir aos poucos."),
}


DEFAULT_CUT = (D("0.20"), "Defina um teto mensal para esta categoria e acompanhe aqui.")


# no orçamento para caber no salário: quanto de cada desejo fica (antes do ajuste final). Menor = corta mais.
# Padrão; preferencias.json (orcamento_manter) sobrescreve por categoria.
KEEP: dict[str, Decimal] = {
    "Apostas": D(0),
    "IOF e taxas": D(0),
    "Eletrônicos": D("0.3"),
    "Delivery": D("0.4"),
    "Compras online": D("0.4"),
    "Outras compras": D("0.4"),
    "Jogos e cartas": D("0.4"),
    "Uber": D("0.5"),
    "99": D("0.5"),
    "Conveniência": D("0.5"),
    "Bares e restaurantes": D("0.5"),
    "Outros (lazer)": D("0.5"),
    "Eventos e ingressos": D("0.5"),
    "Roupas e acessórios": D("0.5"),
    "Viagem": D("0.5"),
    "Livros": D("0.6"),
    "Streaming e música": D("0.7"),
    "Nuvem e apps": D("0.7"),
    "Outras assinaturas": D("0.7"),
    "Fumo e tabacaria": D("0.8"),
}


DEFAULT_KEEP = D("0.6")


UNKNOWN_KEEP = D("0.5")


@dataclass
class CategoryUse:
    category: str
    group: str
    kind: str  # "necessidade" | "desejo" | "não identificado"
    monthly: Decimal
    places: list[tuple[str, Decimal]] = field(default_factory=list)  # (onde, por mês)
    trend: Decimal | None = None  # variação dos últimos 3 meses x os anteriores


@dataclass
class Cut:
    category: str
    group: str
    monthly: Decimal  # gasta hoje, por mês
    target: Decimal  # teto sugerido, por mês
    saving: Decimal  # economia por mês
    action: str
    places: list[tuple[str, Decimal]]
    trend: Decimal | None
    in_plan: bool = False


def kind_of(category: str, group: str, prefs: Preferences = DEFAULTS) -> str:
    if category in prefs.nao_necessidade:
        return "desejo"
    return "necessidade" if group in prefs.necessidade_grupos or category in prefs.necessidade_categorias else "desejo"


def stopped(cat: str, group: str, kind: str, last_seen: dict, last_day: date, prefs: Preferences = DEFAULTS) -> bool:
    """Desejo ou dívida que não aparece há mais de `dias_para_parou` dias. Conta da casa atrasada não é "parou"."""
    if kind == "necessidade" and group != "Dívidas e taxas":
        return False
    seen = last_seen.get(cat)
    return seen is not None and (last_day - seen).days > prefs.dias_para_parou


def budget(categories: list[CategoryUse], limit: Decimal, keep: dict[str, Decimal] | None = None) -> list[Cut]:
    """Orçamento para o mês caber em `limit` (o salário, menos o que você quer guardar).

    Necessidades ficam como estão. O que sobra vira teto para os desejos e para o não identificado:
    cada um mantém uma parte do que gasta hoje (KEEP: corta mais o que é mais fácil cortar) e, se
    ainda não couber, todos os tetos encolhem na mesma proporção até caber.
    """
    needs = sum((c.monthly for c in categories if c.kind == "necessidade"), D(0))
    available = max(limit - needs, D(0))
    flexible = [c for c in categories if c.kind != "necessidade"]
    fractions = {**KEEP, **(keep or {})}
    kept = {
        c.category: c.monthly
        * fractions.get(c.category, UNKNOWN_KEEP if c.kind == "não identificado" else DEFAULT_KEEP)
        for c in flexible
    }
    total_today = sum((c.monthly for c in flexible), D(0))
    total_kept = sum(kept.values(), D(0))
    if total_today <= available:  # já cabe: o teto é o gasto de hoje
        scale, kept = D(1), {c.category: c.monthly for c in flexible}
    else:
        scale = min(D(1), available / total_kept) if total_kept else D(0)
    out = []
    for c in flexible:
        cap = (kept[c.category] * scale).quantize(D("0.01"))
        rate_action = (
            CUTS.get(c.category, DEFAULT_CUT)[1]
            if c.kind == "desejo"
            else ("Classifique estes lançamentos (tela Categorias): sem saber o que são, não dá para planejar.")
        )
        out.append(
            Cut(
                c.category,
                c.group,
                c.monthly,
                cap,
                c.monthly - cap,
                rate_action,
                c.places,
                c.trend,
                in_plan=c.monthly - cap > 0,
            )
        )
    out.sort(key=lambda x: -x.saving)
    return out
