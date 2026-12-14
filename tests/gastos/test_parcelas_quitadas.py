"""Parcelas antecipadas (data/cartoes/quitacoes.json): compras parceladas até o dia não projetam mais parcelas."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

from financas.gastos.cartoes.analysis import installments
from financas.gastos.cartoes.models import Statement, Transaction
from financas.gastos.cartoes.repository import StatementRepository
from financas.gastos.fixas.service import _monthly, session_bills
from financas.gastos.fixas.store import FixedStore


def _fatura() -> Statement:
    antiga = Transaction(date(2026, 11, 2), "LOJA EXEMPLO 2/10", D("73.67"), "LOJAEXEMPLO", None, (2, 10))
    nova = Transaction(date(2026, 12, 20), "LOJA NOVA 1/3", D("50"), "LOJANOVA", None, (1, 3))
    avista = Transaction(date(2026, 11, 5), "MERCADO", D("20"), "MERCADO", None)
    return Statement(
        "nubank",
        "Nubank",
        "",
        date(2026, 12, 26),
        date(2026, 12, 19),
        D("143.67"),
        None,
        transactions=[antiga, nova, avista],
    )


def test_parcelas_compradas_ate_a_quitacao_somem_da_projecao():
    repo = StatementRepository(Path("."), None, paid_off={"nubank": date(2026, 12, 14)})
    fatura = repo._mark_paid(_fatura())
    assert [i.merchant for i in installments(fatura, {})] == ["LOJANOVA"]
    assert fatura.total == D("143.67")  # o histórico da fatura não muda


def test_sem_quitacao_fica_igual():
    fatura = _fatura()
    assert StatementRepository(Path("."), None)._mark_paid(fatura) is fatura
    assert len(installments(fatura, {})) == 2


def test_valor_mensal_informado_vale_mais_que_a_media(tmp_path):
    store = FixedStore(tmp_path / "fixas.json")
    store.set_monthly("Celular", D("51.03"))
    mine = store.load()["mensal"]["Celular"]
    assert _monthly({"2026-12": D("102.06")}, None, mine) == D("51.03")
    assert _monthly({"2026-12": D("102.06")}, None, None) == D("102.06")
    store.set_monthly("Celular", None)
    assert "Celular" not in store.load()["mensal"]


def test_sessoes_semanais_valem_sessoes_do_mes_vezes_preco():
    pix = [date(2026, 10, 9), date(2026, 11, 10), date(2026, 12, 8)]
    bills = session_bills(pix, D("170"), 4, date(2027, 2, 28))  # sessões às sextas
    assert [(d.isoformat(), n, v) for d, n, v in bills] == [
        ("2027-01-09", 5, D("850")),  # sextas depois de 08/12: 11, 18, 25/12, 01 e 08/01
        ("2027-02-09", 4, D("680")),  # 15, 22, 29/01 e 05/02
    ]
