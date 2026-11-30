from datetime import date
from decimal import Decimal as D

from financas.modules.cartoes.analysis import categorize
from financas.modules.cartoes.readers.nubank import parse_text

TEXT = """Olá, João.
Data de vencimento: 26 JAN 2026
Período vigente: 19 DEZ a 19 JAN
Limite total do cartão de crédito: R$ 12.800,00
JOAO EXEMPLO DA SILVA
FATURA 26 JAN 2026 EMISSÃO E ENVIO 19 JAN 2026
RESUMO DA FATURA ATUAL
Total a pagar R$ 1.050,10
Saldo em aberto da próxima fatura R$ 109,63
Saldo em aberto total R$ 219,26
Utilizado Disponível
Limite total R$ 2.891,50 R$ 12.800,00
TRANSAÇÕES DE 19 DEZ A 19 JAN
Joao E D Silva R$ 1.050,10
19 DEZ •••• 2222 Oxxo Paiva R$ 20,10
19 DEZ Uber - NuPay R$ 37,95
25 DEZ Estorno de "Ifd*Arcos Dourados Com" −R$ 49,40
25 DEZ •••• 2222 Ifd*Arcos Dourados Com R$ 78,98
30 DEZ •••• 1111 Meruruliberdade - Parcela 1/3 R$ 109,64
05 JAN •••• 1111 Antecipada - Amazon - Parcela 3/10 R$ 587,90
06 JAN •••• 1111 Apple.Com/Bill R$ 34,90
07 JAN •••• 2222 Petz Digital R$ 194,66
29 JAN IOF de atraso R$ 2,97
1 de 5
JOAO EXEMPLO DA SILVA
TRANSAÇÕES DE 19 DEZ A 19 JAN
08 JAN •••• 2222 Lojinha Desconhecida R$ 32,40
Pagamentos -R$ 705,43
26 DEZ Pagamento em 26 DEZ −R$ 705,43
"""


def test_nubank_invoice_is_read_and_checked():
    s = parse_text(TEXT, file_name="nu.pdf")
    assert (s.bank, s.due, s.closing, s.total, s.competence) == (
        "Nubank",
        date(2026, 1, 26),
        date(2026, 1, 19),
        D("1050.10"),
        "2026-01",
    )
    assert s.problems == []  # soma = subtotal do titular
    assert s.spent == D("1050.10")
    assert len(s.transactions) == 10
    assert (s.limit_total, s.limit_available, s.next_installments) == (D("12800.00"), D("9908.50"), D("109.63"))
    assert s.card_last4 == "1111/2222"
    first, uber, estorno = s.transactions[:3]
    assert first.day == date(2025, 12, 19)  # dezembro é do ano anterior
    assert (uber.description, uber.merchant) == ("Uber", "UBER")
    assert (estorno.kind, estorno.merchant) == ("estorno", s.transactions[3].merchant)
    parcel, early = s.transactions[4], s.transactions[5]
    assert (parcel.description, parcel.installment) == ("Meruruliberdade", (1, 3))
    assert (early.description, early.installment) == ("Amazon", (3, 10))
    assert s.transactions[8].kind == "iof"


def test_wrong_sum_is_reported():
    s = parse_text(TEXT.replace("Joao E D Silva R$ 1.050,10", "Joao E D Silva R$ 1.000,00"), file_name="nu.pdf")
    assert s.problems
    assert "difere do total impresso" in s.problems[0]


def test_categories_by_name_when_the_bank_has_none():
    s = parse_text(TEXT, file_name="nu.pdf")
    got = {sp.txn.description: (sp.category, sp.source) for sp in categorize([s], {"LOJINHADES": "Compras"})}
    assert got["Uber"] == ("Uber", "automática")
    assert got["Oxxo Paiva"] == ("Conveniência", "automática")
    assert got["Petz Digital"] == ("Pets", "automática")
    assert got["Amazon"] == ("Compras online", "automática")
    assert got["Apple.Com/Bill"] == ("Nuvem e apps", "automática")
    assert got["Lojinha Desconhecida"] == ("Outras compras", "você")
