"""Último dia ainda sem a batida de saída: fica fora do banco e a tela avisa (dados sintéticos)."""

from datetime import date

from conftest import make_client, workdays, write_timesheet

FULL = ["09:00", "12:00", "13:00", "19:00"]  # 9h: +1h por dia


def _client(tmp_path, last_day_punches):
    client = make_client(tmp_path, with_data=False)
    days = workdays(date(2026, 11, 11), 5)
    rows = dict.fromkeys(days[:-1], FULL) | {days[-1]: last_day_punches}
    write_timesheet(tmp_path / "ponto" / "ponto.xlsx", rows)
    return client, days[-1]


def test_day_in_progress_does_not_debit_the_bank(tmp_path):
    client, last = _client(tmp_path, ["10:13", "15:05", "16:34", None])
    body = client.get("/api/banco-horas/resumo").json()
    assert body["as_of"] == last.isoformat()
    assert body["balance_now"]["minutes"] == 4 * 60  # só os 4 dias fechados (+1h cada)
    assert f"{last:%d/%m/%Y} ainda está sem a batida de saída" in " ".join(body["warnings"])
    [today] = [d for d in client.get("/api/banco-horas/dias").json() if d["day"] == last.isoformat()]
    assert (today["worked_minutes"], today["credit_minutes"]) == (292, 0)


def test_closed_day_counts_normally(tmp_path):
    client, _ = _client(tmp_path, FULL)
    body = client.get("/api/banco-horas/resumo").json()
    assert body["balance_now"]["minutes"] == 5 * 60
    assert not [w for w in body["warnings"] if "sem a batida de saída" in w]
