"""Confere se as telas mostram o mesmo número para o mesmo dado (com o app rodando).

Uso: python scripts/conferir_telas.py [http://127.0.0.1:8765]
Cada linha diz o dado, o valor em cada tela e se bate. Sai com código 1 se algo não bater.
"""

from __future__ import annotations

import json
import sys
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
TOL = 0.01


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE}{path}", timeout=120) as r:  # noqa: S310 (só o app local)
        return json.loads(r.read().decode("utf-8"))


def money(v) -> str:
    return "-" if v is None else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def main() -> int:
    s = {
        n: get(f"/api/{n}/resumo")
        for n in ("patrimonio", "inicio", "plano", "apartamento", "fixas", "fgts", "mes", "salario")
    }
    today = s["inicio"]["today"]
    month = today[:7]
    plan_month = next(m for m in s["plano"]["months"] if m["competence"] == month)
    steps = s["inicio"]["cash"]["steps"]
    fixed_names = {i["name"]: i["monthly"] for i in s["fixas"]["items"] if not i["hidden"]}

    checks: list[tuple[str, dict[str, float | None]]] = [
        (
            "Cofrinho hoje",
            {
                "Cofrinho e caixa": s["patrimonio"]["savings"],
                "Início (lista)": s["inicio"]["cash"]["savings"],
                "Início (imóvel)": s["inicio"]["home"]["savings"],
                "Apartamento": s["apartamento"]["savings_today"],
            },
        ),
        (
            "FGTS hoje",
            {
                "FGTS": s["fgts"]["estimate_today"],
                "Cofrinho e caixa": s["patrimonio"]["fgts"],
                "Início": s["inicio"]["home"]["fgts"],
                "Apartamento": s["apartamento"]["fgts_today"],
            },
        ),
        (
            f"Vai para o cofrinho em {month}",
            {
                "Plano": plan_month["goal"],
                "Início": sum(st["save"] - st["withdraw"] for st in steps if st["day"][:7] == month),
            },
        ),
        (
            "Despesas fixas por mês",
            {"Fixas e assinaturas": s["fixas"]["fixed_month"], "Plano": plan_month["fixed"]},
        ),
        (
            "Parcelas por mês",
            {"Fixas e assinaturas": s["fixas"]["parcels_month"], "Plano": plan_month["parcels"]},
        ),
        (
            "Dia a dia do plano",
            {"Plano": plan_month["daily"], "Início": (s["inicio"]["spend"] or {}).get("budget")},
        ),
    ]
    # salário previsto: Salário x Início x Calendário, dia a dia
    salary = {
        (e["day"], round(e["net"], 2)) for e in s["salario"]["entries"] if e.get("projected") and e["day"] >= today
    }
    regular = {
        (st["day"], round(st["amount"], 2)) for st in steps if st["amount"] > 0 and st["label"] != "Mercado Livre"
    }
    cal = {
        (e["day"], round(e["amount"], 2))
        for e in s["mes"]["events"]
        if e["day"] >= today and e.get("direction") == "entrada" and e.get("status") == "previsto"
    }
    # contas fixas da lista do Início: o valor tem que ser o das Fixas (ou o pago no extrato)
    bills = [(st["label"], -st["amount"], fixed_names.get(st["label"])) for st in steps if st["fixed_id"]]

    bad = 0
    for name, values in checks:
        known = [v for v in values.values() if v is not None]
        ok = bool(known) and max(known) - min(known) <= TOL
        bad += not ok
        print(f"{'OK ' if ok else 'ERRO'} {name}: " + " · ".join(f"{k} {money(v)}" for k, v in values.items()))
    month_salary = {x for x in salary if x[0][:7] == month}
    for label, got in (("Início", regular), ("Calendário", cal)):
        missing = {x for x in month_salary if x not in got}
        bad += bool(missing)
        print(
            f"{'OK ' if not missing else 'ERRO'} Salário previsto do mês: Salário x {label}"
            + (f" (faltam {sorted(missing)})" if missing else "")
        )
    for label, value, fixed in bills:
        ok = fixed is not None and abs(value - fixed) <= TOL
        print(f"{'OK ' if ok else 'ERRO'} {label}: Início {money(value)} · Fixas {money(fixed)}")
        bad += not ok
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
