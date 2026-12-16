"""Análise do Mercado Livre: retorno do investimento, eficiência das importações, giro e insights."""

from datetime import date

from financas.mercado_livre.vendas.presenter import present_summary
from financas.mercado_livre.vendas.service import MercadoLivreService

TODAY = date(2026, 12, 7)


def _service(tmp_path):
    service = MercadoLivreService(tmp_path, TODAY)
    service.add_import([{"produto": "Controle", "quantidade": 1, "custo_unitario": "0"}], "90,61", "146,51",
                       date(2026, 10, 30))  # fmt: skip
    service.add_import(
        [{"produto": "Card Set", "quantidade": 2, "custo_unitario": "100"},
         {"produto": "Brinco", "quantidade": 1, "custo_unitario": "20", "pessoal": True}],
        "180", None, date(2026, 9, 1),
    )  # fmt: skip
    service.add_import([{"produto": "Booster", "quantidade": 1, "custo_unitario": "1000"}], "100", None,
                       date(2026, 11, 20))  # fmt: skip
    service.add_sale("Controle", 1, "1204,54", TODAY, release=date(2027, 1, 4))
    return service


def test_capital_counts_only_what_is_for_sale(tmp_path):
    a = present_summary(_service(tmp_path).state(), None, TODAY).analysis
    c = a.capital
    # 237,12 + (200 + 120 de frete: 2 de 3 unidades) + 1100 = 1657,12 (o brinco e a parte dele ficam fora)
    assert (c.invested, c.recovered, c.to_receive) == (1657.12, 0.0, 1204.54)
    assert (c.missing, c.profit) == (452.58, 967.42)
    assert c.stock_value == 1420.0
    assert a.days_to_sell == 38.0


def test_efficiency_turnover_and_insights(tmp_path):
    a = present_summary(_service(tmp_path).state(), None, TODAY).analysis
    by_id = {e.id: e for e in a.efficiency}
    assert (by_id[2].freight_pct, by_id[2].heavy) == (60.0, True)  # 120 de frete para 200 em produtos
    assert (by_id[3].freight_pct, by_id[3].heavy) == (10.0, False)
    assert by_id[1].freight_pct is None  # produto de R$ 0
    turns = {t.name: t for t in a.turnover}
    assert set(turns) == {"Card Set", "Booster"}  # o controle foi vendido; o brinco é pessoal
    assert (turns["Card Set"].days, turns["Booster"].share_pct) == (97, 77.5)
    titles = [i.title for i in a.insights]
    assert titles[0] == "Faltam R$ 452,58 para recuperar o investido"
    assert any(t.startswith("O frete sai por volta de") for t in titles)
    assert "77% do capital parado está em um produto" in titles
    assert "2 importação(ões) ainda sem imposto" in titles
    assert "1 produto(s) parado(s) há mais de 60 dias" in titles


def test_old_stock_costs_nothing_and_its_sale_is_all_profit(tmp_path):
    service = _service(tmp_path)
    service.add_old_stock([("Boneco Antigo", 3, "50,00"), ("Booster", 1, "999")])
    state = service.state()
    summary = present_summary(state, None, TODAY)
    old = next(i for i in summary.stock if i.name == "Boneco Antigo")
    assert (old.available, old.lots[0].unit_cost, old.stock_value, old.old_units, old.old_unit_paid) == (
        3,
        0.0,
        0.0,
        3,
        50.0,
    )
    booster = next(i for i in summary.stock if i.name == "Booster")
    # cada um pelo que custou: o antigo (já pago) sai primeiro, depois o da importação
    assert [(lot.old, lot.unit_cost) for lot in booster.lots] == [(True, 0.0), (False, 1100.0)]
    c = summary.analysis.capital
    assert (c.invested, c.stock_value) == (1657.12, 1420.0)  # nada do antigo entra como investimento
    assert len(summary.imports) == 3  # o antigo não vira importação
    assert summary.import_stats.units == 4

    sale = service.add_sale("Boneco Antigo", 1, "120,00", TODAY)
    assert (sale.cost, sale.profit) == (0, 120)
    service.add_import([{"produto": "Novo", "quantidade": 1, "custo_unitario": "10"}], None, None, TODAY)
    assert all(p.order is None for p in service.state().purchases if p.old)  # não ganha número de importação
