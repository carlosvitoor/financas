"""Começo dos dados (settings.start): o que é de antes fica na pasta, mas não conta."""

from datetime import date
from decimal import Decimal as D
from pathlib import Path

from financas.gastos.cartoes.models import Statement
from financas.gastos.cartoes.repository import StatementRepository
from financas.gastos.conta.models import AccountStatement, Entry
from financas.gastos.conta.repository import AccountRepository

START = date(2026, 10, 11)


def _entry(day: int, month: int, amount: str) -> Entry:
    return Entry(date(2026, month, day), "PIX", "FULANO", D(amount))


def test_extrato_cortado_abre_no_comeco_com_o_saldo_do_dia():
    statement = AccountStatement(
        "Itaú",
        "FULANO",
        "0000/00000-0",
        date(2026, 10, 1),
        date(2026, 10, 31),
        None,
        D("100"),
        D("130"),
        [_entry(5, 10, "-50"), _entry(20, 10, "80")],
    )
    cut = AccountRepository(Path("."), None, START)._cut(statement)
    assert cut.start == START
    assert cut.opening == D("50")  # 100 - 50 do dia 05/10
    assert [e.day for e in cut.entries] == [date(2026, 10, 20)]
    assert not cut.full_month  # mês cortado não entra nas médias mensais


def test_extrato_sem_comeco_fica_igual():
    statement = AccountStatement("Itaú", "", "", date(2026, 10, 1), date(2026, 10, 31), None, D("1"), D("1"))
    assert AccountRepository(Path("."), None)._cut(statement) is statement


def test_extrato_de_antes_do_comeco_nem_e_lido():
    repo = AccountRepository(Path("."), None, START)
    assert repo._before_start("itau_2026-09.pdf")
    assert not repo._before_start("itau_2026-10.pdf")
    assert repo._before_start("itau_2026-09-01_a_2026-10-10.pdf")
    assert not repo._before_start("itau_2026-10-01_a_2026-10-11.pdf")
    assert not repo._before_start("document.pdf")  # sem nome padrão: lê para descobrir o período


def test_fatura_conta_se_fechou_a_partir_do_comeco():
    repo = StatementRepository(Path("."), None, START)

    def fatura(closing: date) -> Statement:
        return Statement("itau", "Itaú", "", closing.replace(day=1), closing, D(0), None)

    assert not repo._in_range(fatura(date(2026, 9, 24)))
    assert repo._in_range(fatura(date(2026, 10, 25)))
    assert repo._before_start("itau_2026-09.pdf")
    assert not repo._before_start("itau_2026-10.pdf")
