from __future__ import annotations

import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from financas.analise.pix import service
from financas.analise.pix.service import (
    PIX,
    ROLES,
    Order,
    Party,
    PersonLine,
    PixLine,
    ResaleView,
    RoleStore,
    Sold,
)
from financas.api.deps import get_context
from financas.context import AppContext
from financas.gastos.api import ENTRADA, SAIDA

router = APIRouter(prefix="/api/pix", tags=["pix"])


class RoleOut(BaseModel):
    value: str
    label: str


class AmountOut(BaseModel):
    value: float
    count: int
    role: str | None
    suggestion: str | None


class PersonOut(BaseModel):
    key: str
    name: str
    direction: str
    count: int
    total: float
    last_day: dt.date
    category: str  # categoria de hoje na Conta corrente
    role: str | None  # quem é (padrão para os Pix dela)
    suggestion: str | None
    amounts: list[AmountOut]
    unit_prices: list[float] = []  # preços por unidade que você deu ao cliente; vazio = o normal (30 ou 35)
    freight: float | None = None  # frete fixo; None = qualquer (0, 10 ou 15)
    freight_rest: bool = False  # o que sobrar do valor é frete
    late: bool = False  # costuma pagar depois do pedido (até 3 dias)
    aside: bool = False  # à parte: não entra no encaixe automático dos pedidos


class NearOut(BaseModel):
    name: str
    value: float
    day: dt.date


class PixOut(BaseModel):
    id: str
    day: dt.date
    direction: str
    key: str
    name: str
    value: float
    category: str
    person_role: str | None
    role: str | None
    source: str  # "você" | "automático" | "conferir" | ""
    reason: str
    resale_amount: bool  # valor com cara de revenda (25/35 por unidade + frete)
    near: list[NearOut]  # Pix para fornecedor até 5 dias antes ou depois (entradas)


class ResaleMonthOut(BaseModel):
    month: str
    sales: float
    at_cost: float  # dos clientes sem lucro
    suppliers: float
    result: float  # vendas - fornecedores
    sales_count: int
    clients: int


class PartyOut(BaseModel):
    key: str
    name: str
    count: int
    total: float
    last_day: dt.date | None
    at_cost: bool


class ResaleOut(BaseModel):
    """A revenda pelos Pix mapeados (provisório, base do novo Negócios)."""

    sales: float
    at_cost: float
    suppliers: float
    result: float
    margin_pct: float | None  # resultado / vendas
    months: list[ResaleMonthOut]
    clients: list[PartyOut]
    suppliers_list: list[PartyOut]


class SoldOut(BaseModel):
    id: str
    name: str
    day: dt.date
    value: float
    options: list[int]  # unidades possíveis pelo valor
    fitted_to: dt.date | None = None  # pedido em que o encaixe automático o pôs (pode tirar de lá)


class OrderOut(BaseModel):
    """Pedido ao fornecedor: 25 por unidade + 30 de frete; a sobra é o que não fecha."""

    id: str
    day: dt.date
    supplier: str
    value: float
    units: int
    targets: list[int]  # unidades do pedido
    kind: str  # "minimo" | "acima" | "fora" (da tabela do fornecedor)
    unit_price: float  # 25 (20+ un.) ou 30 (10 a 19 un.); 0 fora da tabela
    freight: float
    remainder: float  # 0 = bate
    note: str  # o que você lembrou que é a sobra
    clients: list[SoldOut]  # quem comprou deste pedido
    source: str  # "você" | "automático" | ""
    closes: bool  # as unidades dos clientes cabem no pedido (o que faltar ficou com você)
    for_me: int  # unidades do pedido que ficaram com você
    gap: int | None  # unidades que faltam (+) ou sobram (-); None sem clientes
    candidates: list[SoldOut]  # Pix de clientes livres até 7 dias antes ou depois
    parts: list[float] = []  # valores dos Pix do mesmo dia juntados neste pedido


class SaleOut(BaseModel):
    """Pix de cliente com as quantidades que ele pode ser e a leitura que você deu (aba Quantidades)."""

    id: str
    key: str
    name: str
    day: dt.date
    value: float
    options: list[int]
    reading_prices: list[float]  # preços por unidade que você marcou; vazio = sem leitura sua
    reading_freight: float | None


class OrderNoteIn(BaseModel):
    id: str
    nota: str = ""  # vazio apaga


class ClientFlagsIn(BaseModel):
    chave: str
    depois: bool | None = None  # costuma pagar depois do pedido
    aparte: bool | None = None  # fica fora do encaixe automático


class ReadingIn(BaseModel):
    id: str  # o Pix do cliente
    unidade: str = ""  # preço(s) por unidade, ex.: "35" ou "30,35"; vazio apaga a leitura
    frete: str = ""  # 0, 5, 10 ou 15; vazio = qualquer


class PriceIn(BaseModel):
    chave: str  # o cliente
    unidade: str = ""  # preço(s) por unidade, ex.: "35" ou "25,30,35"; vazio apaga
    frete: str = ""  # frete fixo; vazio = qualquer (0, 10 ou 15)


class OrderClientsIn(BaseModel):
    id: str  # o pedido (Pix para o fornecedor)
    pix: list[str] = []  # Pix dos clientes; vazio volta para o automático


class SummaryOut(BaseModel):
    roles: dict[str, list[RoleOut]]  # direção -> papéis possíveis, na ordem
    people: list[PersonOut]
    pix: list[PixOut]  # do mais recente para o mais antigo
    totals: dict[str, dict[str, float]]  # direção -> papel ("" = sem papel) -> total
    pending: int  # Pix sem papel
    to_check: int  # Pix com papel calculado que pede sua conferência
    people_pending: int  # pessoas sem papel nem sugestão
    resale: ResaleOut
    orders: list[OrderOut]  # do mais recente para o mais antigo
    sales: list[SaleOut]  # Pix de clientes, do mais antigo para o mais novo
    reading_freights: list[float]  # fretes que dá para marcar num Pix
    unit_cost: float
    order_freight: float
    problems: list[str]


class RoleIn(BaseModel):
    direcao: str
    chave: str
    valor: str | None = None  # vazio: a pessoa inteira; com valor: só os Pix desse valor
    papel: str | None = None  # None apaga a regra


class PixRoleIn(BaseModel):
    id: str
    papel: str | None = None  # None volta para o papel calculado


class SavedOut(BaseModel):
    message: str


def _f(v: Decimal) -> float:
    return float(round(v, 2))


def _person(p: PersonLine, prices: dict) -> PersonOut:
    fixed = service.fixed_price(prices, p.key) if p.direction == ENTRADA else None
    return PersonOut(
        unit_prices=[_f(u) for u in fixed[0]] if fixed else [],
        freight=_f(fixed[1]) if fixed and fixed[1] not in (None, service.REST) else None,
        freight_rest=bool(fixed and fixed[1] == service.REST),
        late=p.direction == ENTRADA and service.client_flag(prices, p.key, service.LATE_FLAG),
        aside=p.direction == ENTRADA and service.client_flag(prices, p.key, service.ASIDE_FLAG),
        key=p.key,
        name=p.name,
        direction=p.direction,
        count=p.count,
        total=_f(p.total),
        last_day=p.last_day,
        category=p.category,
        role=p.role,
        suggestion=p.suggestion,
        amounts=[AmountOut(value=_f(a.value), count=a.count, role=a.role, suggestion=a.suggestion) for a in p.amounts],
    )


def _pix(p: PixLine) -> PixOut:
    return PixOut(
        id=p.id,
        day=p.day,
        direction=p.direction,
        key=p.key,
        name=p.name,
        value=_f(p.value),
        category=p.category,
        person_role=p.person_role,
        role=p.role,
        source=p.source,
        reason=p.reason,
        resale_amount=p.resale_amount,
        near=[NearOut(name=n.name, value=_f(n.value), day=n.day) for n in p.near],
    )


def _party(p: Party) -> PartyOut:
    return PartyOut(key=p.key, name=p.name, count=p.count, total=_f(p.total), last_day=p.last_day, at_cost=p.at_cost)


def _resale(v: ResaleView) -> ResaleOut:
    result = v.sales - v.suppliers_total
    return ResaleOut(
        sales=_f(v.sales),
        at_cost=_f(v.at_cost),
        suppliers=_f(v.suppliers_total),
        result=_f(result),
        margin_pct=_f(result / v.sales * 100) if v.sales else None,
        months=[
            ResaleMonthOut(
                month=m.month,
                sales=_f(m.sales),
                at_cost=_f(m.at_cost),
                suppliers=_f(m.suppliers),
                result=_f(m.result),
                sales_count=m.sales_count,
                clients=len(m.clients),
            )
            for m in v.months
        ],
        clients=[_party(p) for p in v.clients],
        suppliers_list=[_party(p) for p in v.suppliers],
    )


def _sold(s: Sold) -> SoldOut:
    return SoldOut(id=s.id, name=s.name, day=s.day, value=_f(s.value), options=s.options, fitted_to=s.fitted_to)


def _order(o: Order) -> OrderOut:
    return OrderOut(
        id=o.id,
        day=o.day,
        supplier=o.supplier,
        value=_f(o.value),
        units=o.units,
        targets=o.targets,
        kind=o.kind,
        unit_price=_f(o.unit_price),
        freight=_f(o.freight),
        remainder=_f(o.remainder),
        note=o.note,
        clients=[_sold(s) for s in o.clients],
        source=o.source,
        closes=o.closes,
        for_me=o.for_me,
        gap=o.gap,
        candidates=[_sold(s) for s in o.candidates],
        parts=[_f(v) for v in o.parts],
    )


@router.get("/resumo", response_model=SummaryOut)
def summary(ctx: AppContext = Depends(get_context)) -> SummaryOut:
    problems, _store, pix_map = service.build(ctx)
    return SummaryOut(
        roles={d: [RoleOut(value=r, label=ROLES[r]) for r in service.BY_DIRECTION[d]] for d in (ENTRADA, SAIDA)},
        people=[_person(p, pix_map.prices) for p in pix_map.people],
        pix=[_pix(p) for p in pix_map.pix],
        totals={d: {r: _f(v) for r, v in t.items()} for d, t in pix_map.totals.items()},
        pending=pix_map.pending,
        to_check=pix_map.to_check,
        people_pending=sum(1 for p in pix_map.people if not (p.role or p.suggestion)),
        resale=_resale(service.resale_view(pix_map.pix)),
        orders=[_order(o) for o in pix_map.orders],
        sales=[
            SaleOut(
                id=s.id,
                key=s.key,
                name=s.name,
                day=s.day,
                value=_f(s.value),
                options=s.options,
                reading_prices=[_f(u) for u in s.reading[0]] if s.reading else [],
                reading_freight=_f(s.reading[1]) if s.reading and s.reading[1] not in (None, service.REST) else None,
            )
            for s in pix_map.sales
        ],
        reading_freights=[_f(f) for f in service.READING_FREIGHTS],
        unit_cost=_f(service.UNIT_COST),
        order_freight=_f(service.ORDER_FREIGHT),
        problems=problems,
    )


@router.post("/papel", response_model=SavedOut)
def set_role(body: RoleIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """Quem é a pessoa (padrão para os Pix dela)."""
    service.check_role(body.direcao, body.papel)
    key = service.rule_key(body.chave, body.valor)
    RoleStore(ctx.settings.sources.conta).save_many([(body.direcao, key, body.papel)])
    return SavedOut(message="Papel salvo." if body.papel else "Regra apagada.")


@router.post("/pedido", response_model=SavedOut)
def set_order_note(body: OrderNoteIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """O que é a sobra de um pedido (o que não fecha em 25 por unidade + 30 de frete)."""
    if service.pix_direction(body.id) != SAIDA:
        raise service.InvalidRoleError("Pedido é um Pix que saiu para o fornecedor.")
    note = " ".join(body.nota.split())
    RoleStore(ctx.settings.sources.conta).save_many([(service.ORDERS, body.id, note or None)])
    return SavedOut(message="Anotado." if note else "Anotação apagada.")


def _money_or_none(text: str, label: str) -> Decimal | None:
    if not text.strip():
        return None
    try:
        value = Decimal(text.strip().replace(",", "."))
    except ArithmeticError:
        raise service.InvalidRoleError(f"{label} inválido: {text}.") from None
    if value < 0:
        raise service.InvalidRoleError(f"{label} não pode ser negativo.")
    return value


def _price_entry(unidade: str, frete: str) -> dict | None:
    """{"unidade": "30,35", "frete": "10"} a partir do que veio da tela; None se não há preço."""
    units = [_money_or_none(u, "Preço por unidade") for u in unidade.split(",") if u.strip()]
    rest = frete.strip() == service.REST_TEXT  # o que sobrar é frete
    freight = None if rest else _money_or_none(frete, "Frete")
    if any(u == 0 for u in units):
        raise service.InvalidRoleError("Preço por unidade deve ser maior que zero.")
    text = ",".join(str(u) for u in sorted(set(units)))
    freight_text = service.REST_TEXT if rest else ("" if freight is None else str(freight))
    return {"unidade": text, "frete": freight_text} if units else None


def _save_client(ctx: AppContext, key: str, changes: dict) -> None:
    """Junta as mudanças na ficha do cliente em "precos" (preço, frete e marcações) sem apagar o resto."""
    store = RoleStore(ctx.settings.sources.conta)
    entry = {**(store.load()[service.PRICES].get(key) or {}), **changes}
    entry = {k: v for k, v in entry.items() if v not in (None, "", False)}
    store.save_many([(service.PRICES, key, entry or None)])


@router.post("/preco", response_model=SavedOut)
def set_price(body: PriceIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """Preços de um cliente (ex.: sempre 35 sem frete; ou "25,30,35"): a quantidade de cada Pix fica mais exata."""
    value = _price_entry(body.unidade, body.frete)
    _save_client(ctx, body.chave, value or {"unidade": None, "frete": None})
    return SavedOut(message="Preço do cliente salvo." if value else "Preço fixo apagado.")


@router.post("/cliente", response_model=SavedOut)
def set_client_flags(body: ClientFlagsIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """Marcações do cliente: paga depois do pedido; à parte (fora do encaixe automático)."""
    changes = {}
    if body.depois is not None:
        changes[service.LATE_FLAG] = body.depois
    if body.aparte is not None:
        changes[service.ASIDE_FLAG] = body.aparte
    _save_client(ctx, body.chave, changes)
    return SavedOut(message="Cliente atualizado.")


@router.post("/unidades", response_model=SavedOut)
def set_reading(body: ReadingIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """A sua leitura de um Pix de cliente (preço por unidade + frete): vence o preço do cliente."""
    if service.pix_direction(body.id) != ENTRADA:
        raise service.InvalidRoleError("A leitura é de um Pix que entrou de um cliente.")
    value = _price_entry(body.unidade, body.frete)
    RoleStore(ctx.settings.sources.conta).save_many([(service.READINGS, body.id, value)])
    return SavedOut(message="Leitura do Pix salva." if value else "Leitura do Pix apagada.")


@router.post("/pedido-clientes", response_model=SavedOut)
def set_order_clients(body: OrderClientsIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """Quem comprou deste pedido (os Pix de clientes que você marcou). Vazio volta para o automático."""
    if service.pix_direction(body.id) != SAIDA:
        raise service.InvalidRoleError("Pedido é um Pix que saiu para o fornecedor.")
    if any(service.pix_direction(i) != ENTRADA for i in body.pix):
        raise service.InvalidRoleError("Os clientes de um pedido são Pix que entraram.")
    _problems, store, pix_map = service.build(ctx)
    # pedido que junta Pix do mesmo dia: a escolha fica no id do primeiro; os outros ids são limpos
    same = next((o.ids for o in pix_map.orders if body.id in o.ids), [body.id])
    picks = store.load()[service.ORDER_CLIENTS]
    taken = {i for order, ids in picks.items() if order not in same for i in ids}
    if clash := [i for i in body.pix if i in taken]:
        raise service.InvalidRoleError(f"{len(clash)} Pix já está(ão) em outro pedido: tire de lá primeiro.")
    store.save_many(
        [(service.ORDER_CLIENTS, part, None) for part in same if part != same[0]]
        + [(service.ORDER_CLIENTS, same[0], list(dict.fromkeys(body.pix)) or None)]
    )
    return SavedOut(message="Clientes do pedido salvos." if body.pix else "O pedido voltou para o automático.")


@router.post("/lancamento", response_model=SavedOut)
def set_pix_role(body: PixRoleIn, ctx: AppContext = Depends(get_context)) -> SavedOut:
    """Papel de um Pix só (vence o da pessoa)."""
    service.check_role(service.pix_direction(body.id), body.papel)
    RoleStore(ctx.settings.sources.conta).save_many([(PIX, body.id, body.papel)])
    return SavedOut(message="Pix marcado." if body.papel else "O Pix voltou para o papel calculado.")
