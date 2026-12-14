"""Início: quanto mandar ao cofrinho a cada entrada e o gasto da fatura aberta."""

from datetime import date
from decimal import Decimal as D

from financas.analise.inicio.domain import Reading, live_spent
from financas.analise.patrimonio.cash import Flow, plan_cash
from financas.analise.patrimonio.events import charges_between


def _d(day: int, month: int = 12, year: int = 2026) -> date:
    return date(year, month, day)


def test_cada_entrada_deixa_so_o_que_as_contas_pedem():
    flows = [
        Flow(_d(15), "Adiantamento", D("3000"), regular=True),
        Flow(_d(18), "13º", D("2000")),
        Flow(_d(26), "Fatura do cartão", D("-200")),
        Flow(_d(30), "Folha", D("2500"), regular=True),
        Flow(_d(8, 1, 2027), "Aluguel", D("-2700")),
    ]
    steps = plan_cash(D(0), flows)
    adiantamento, decimo, _, folha, aluguel = steps
    assert adiantamento.keep == D("400")  # fatura 200 + 200 que a folha não cobre do aluguel
    assert adiantamento.save == D("2600")
    assert adiantamento.covers == ("Fatura do cartão 26/12",)
    assert adiantamento.top_up == D("200")  # completa o aluguel depois da folha
    assert adiantamento.top_up_after == "Folha 30/12"
    assert decimo.save == D("2000")  # extra vai inteiro
    assert folha.keep == D("2500")
    assert aluguel.withdraw == D(0)


def test_conta_que_nao_cabe_sai_do_cofrinho():
    steps = plan_cash(D(0), [Flow(_d(10), "Luz", D("-300"))])
    assert steps[0].withdraw == D("300")


def test_gasto_ao_vivo_desconta_o_que_ja_estava_na_fatura():
    leituras = [Reading(_d(14), D("100")), Reading(_d(20), D("450"))]
    assert live_spent(leituras, _d(15), _d(19, 11)) == (D("350"), _d(20))
    assert live_spent(leituras, _d(15), _d(20)) is None  # o PDF já cobre essas compras


def test_fatura_quitada_so_soma_as_cobrancas_que_ainda_vao_cair():
    cobrancas = [(15, D("11.24")), (26, D("129.90")), (1, D("31.90"))]
    assert charges_between(cobrancas, _d(14), _d(25)) == D("11.24")  # academia (26) e Spotify (01) ficam para depois
