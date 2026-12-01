"""Leitores de fatura de cartão: um arquivo por banco, com `READER = Reader(...)`.

meta de cada leitor: bank (nome), payment_in_account (como o pagamento da fatura aparece no extrato)
e name_in_account (nome do banco num boleto/QR pago, conferido pelo valor da fatura).
"""

from financas.core.readers import Readers, pdf_text

# as duas primeiras páginas bastam para reconhecer o banco (e é bem mais rápido que ler tudo)
READERS = Readers("fatura de cartão", __name__, sample=lambda path: pdf_text(path, 2))
