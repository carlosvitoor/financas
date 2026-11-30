from decimal import Decimal as D


def test_savings_is_saved_and_shared_with_the_reserve(tmp_path):
    from test_api import make_client

    client = make_client(tmp_path)
    assert client.post("/api/patrimonio/cofrinho", json={"value": 17756.06, "day": "2026-11-27"}).status_code == 200
    body = client.get("/api/patrimonio/resumo").json()
    assert body["savings"] == 17756.06 and body["savings_informed_day"] == "2026-11-27"
    from financas.modules.economia.store import SettingsStore

    assert SettingsStore(tmp_path / "processado" / "economia.json").load().reserve_now == D("17756.06")


def test_future_salary_is_read_from_the_statement():
    from financas.modules.conta.readers.itau import FUTURE

    m = FUTURE.match("30/11/2026 SALÁRIO REMUNERACAO/SALARIO 2.604,24")
    assert m and m.group(1) == "30/11/2026" and m.group(3) == "2.604,24"


def test_open_bill_value_is_saved_and_cleared(tmp_path):
    from financas.modules.patrimonio.store import Store
    from datetime import date

    store = Store(tmp_path / "patrimonio.json")
    store.save(D("100"), date(2026, 11, 27))
    store.save_open_bill("itau", D("1500.50"), date(2026, 12, 5))
    assert store.load().value == D("100")                       # não apaga o cofrinho
    assert store.open_bills()["itau"].value == D("1500.5")
    store.save_open_bill("itau", None, date(2026, 12, 6))
    assert "itau" not in store.open_bills()


def test_preferences_come_from_data_file(tmp_path):
    from financas.core.preferences import Preferences

    (tmp_path / "preferencias.json").write_text('{"sessoes_semanais": {"Terapia": 170}, "nao_necessidade": ["Mercado"]}', encoding="utf-8")
    prefs = Preferences.load(tmp_path / "preferencias.json")
    assert prefs.sessoes_semanais == {"Terapia": D("170")} and "Mercado" in prefs.nao_necessidade
    assert "Moradia" in prefs.necessidade_grupos                       # o que não está no arquivo fica no padrão
    assert Preferences.load(tmp_path / "nao_existe.json").sessoes_semanais == {}


def test_cycles_go_from_advance_to_advance():
    from datetime import date

    from financas.modules.patrimonio.cycles import Event, Pay, cycles

    ev = [
        Event(date(2026, 11, 30), "Folha", D("2600"), "salário", pay=Pay.PAYROLL),
        Event(date(2026, 12, 1), "Fatura Itaú", D("-7000"), "fatura"),
        Event(date(2026, 12, 15), "Adiantamento", D("3700"), "salário", pay=Pay.ADVANCE),
        Event(date(2026, 12, 18), "13º · 2ª parcela", D("3900"), "salário", pay=Pay.EXTRA),
        Event(date(2026, 12, 30), "Folha", D("3100"), "salário", pay=Pay.PAYROLL),
        Event(date(2027, 1, 7), "Aluguel", D("-3600"), "conta fixa"),
    ]
    out = cycles(ev, D("2400"), D("17000"), date(2026, 11, 27), date(2027, 1, 14))
    assert [c.start for c in out] == [date(2026, 11, 28), date(2026, 12, 15)]
    assert out[0].withdraw == D("2000") and out[0].room == 0                 # 2400 + 2600 - 7000
    assert out[1].income == D("6800") and out[1].room == D("3200")           # 13º fica de fora do teto
    assert out[1].keep == D("500")                                           # aluguel 3600 - folha 3100
    assert out[1].savings_end == D("15000") + D("3900")
