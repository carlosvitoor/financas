"""Registro das telas do sistema completo: junta as portas dos assuntos e da camada de análise.

Cada assunto (Trabalho, Gastos, Mercado Livre, Revenda) e a análise entregam as telas já ligadas ao que
publicam. Aqui só se decide quais entram e em que ordem aparecem no menu. Tela nova: publique o SPEC na porta e inclua-o em _ORDER.
"""

from __future__ import annotations

from dataclasses import replace

from financas.analise.api import APARTAMENTO_SPEC as APARTAMENTO
from financas.analise.api import CONTA_SPEC as CONTA
from financas.analise.api import FINANCIAMENTO_SPEC as FINANCIAMENTO
from financas.analise.api import INICIO_SPEC as INICIO
from financas.analise.api import MES_SPEC as MES
from financas.analise.api import PAINEL_SPEC as PAINEL
from financas.analise.api import PATRIMONIO_SPEC as PATRIMONIO
from financas.analise.api import PLANO_SPEC as PLANO
from financas.core.modules import GROUPS, ModuleSpec
from financas.gastos.api import BENEFICIOS_SPEC as BENEFICIOS
from financas.gastos.api import CARTOES_SPEC as CARTOES
from financas.gastos.api import CATEGORIAS_SPEC as CATEGORIAS
from financas.gastos.api import ECONOMIZAR_SPEC as ECONOMIZAR
from financas.gastos.api import FIXAS_SPEC as FIXAS
from financas.gastos.api import GASTOS_SPEC as GASTOS
from financas.mercado_livre.api import MERCADO_LIVRE_SPEC as MERCADO_LIVRE
from financas.revenda.api import REVENDA_SPEC as REVENDA
from financas.trabalho.api import BANCO_HORAS_SPEC as BANCO_HORAS
from financas.trabalho.api import FERIAS_SPEC as FERIAS
from financas.trabalho.api import FGTS_SPEC as FGTS
from financas.trabalho.api import RESCISAO_SPEC as RESCISAO
from financas.trabalho.api import SALARIO_SPEC as SALARIO

# Menu: cada área é um item; as telas dela viram abas, nesta ordem, com o nome da aba.
_MENU = (
    ("Início", ((MES, "Mês a mês"), (INICIO, "O que fazer com o dinheiro"))),
    (
        "Gastos",
        (
            (GASTOS, "Mês"),
            (CARTOES, "Cartões"),
            (CONTA, "Conta corrente"),
            (ECONOMIZAR, "Onde economizar"),
            (CATEGORIAS, "Classificar"),
        ),
    ),
    (
        "Contas e assinaturas",
        ((FIXAS, "Fixas e assinaturas"), (BENEFICIOS, "Cartão de benefícios")),
    ),
    (
        "Meta do imóvel",
        (
            (APARTAMENTO, "Apartamento"),
            (FINANCIAMENTO, "Financiamento"),
            (PLANO, "Plano"),
            (PATRIMONIO, "Cofrinho e caixa"),
            (FGTS, "FGTS"),
        ),
    ),
    (
        "Trabalho e negócios",
        (
            (SALARIO, "Salário"),
            (BANCO_HORAS, "Banco de horas"),
            (FERIAS, "Férias"),
            (RESCISAO, "Rescisão"),
            (MERCADO_LIVRE, "Mercado Livre"),
            (REVENDA, "Revenda"),
        ),
    ),
)
_HIDDEN = (PAINEL,)  # a rota continua (outras partes usam), mas fica fora do menu: o Início responde por ela

MODULES: tuple[ModuleSpec, ...] = tuple(
    replace(spec, group=area, title=title) for area, items in _MENU for spec, title in items
) + tuple(replace(spec, group=GROUPS[0], menu=False) for spec in _HIDDEN)

__all__ = ["MODULES", "ModuleSpec"]
