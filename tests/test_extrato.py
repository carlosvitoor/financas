from datetime import date
from decimal import Decimal as D

from financas.modules.conta.classify import classify
from financas.modules.conta.models import Entry
from financas.modules.extrato.service import UNEXPLAINED, subject

HOLDER = "JOAO EXEMPLO DA SILVA"


def e(day, kind, description, amount):
    return Entry(date.fromisoformat(day), kind, description, D(amount))


def test_subjects_and_what_is_unexplained():
    moves = classify(
        [
            e("2026-11-13", "SALÁRIO", "EMPRESA EXEMPLO S.", "3400.00"),
            e("2026-11-09", "PAGAMENTO DE PIX QR CODE", "QUINTOANDAR", "-1278.73"),
            e("2026-11-05", "PIX ENVIADO", "CARLA EXEMPLO NUNES", "-1325.00"),  # Pix para pessoa: sem explicação
            e("2026-11-03", "PIX RECEBIDO", "DIEGO EXEMPLO ALVES", "110.00"),  # Pix recebido sem categoria
            e("2026-11-10", "RESGATE", "COFRINHOS", "1500.00"),
            e("2026-11-24", "PIX ENVIADO", "MARIA EXEMPLO SOUZA", "-220.00"),
        ],
        {"saida": {"MARIA EXEMPLO SOUZA": "Fornecedor"}, "entrada": {}},
        HOLDER,
    )
    got = [subject(m) for m in moves]
    assert got == [
        "Salário",
        "Moradia",
        UNEXPLAINED,
        UNEXPLAINED,
        "Resgate dos cofrinhos",
        "Outros",
    ]  # categoria sua sem grupo cadastrado: "Outros"


def test_api_without_statements(tmp_path):
    from test_api import make_client

    body = make_client(tmp_path).get("/api/extrato/resumo").json()
    assert body["entradas"] == []
    assert body["pending"] == []
    assert body["balance_ok"] is None
