"""O que você decide sobre as despesas fixas: data/processado/fixas.json."""

from __future__ import annotations

import threading
from decimal import Decimal
from pathlib import Path

from financas.core.jsonfile import JsonFile

_LOCK = threading.Lock()  # ler, mudar e gravar sem outra mudança no meio


class FixedStore:
    """data/processado/fixas.json: {"grupos": {pagador: despesa}, "nao_fixas": [ids],
    "valores": {despesa: {"AAAA-MM": "510.00"}}, "mensal": {despesa: "51.03"}}
    (valores: cobrança que você já sabe antes do extrato; mensal: o valor de todo mês, no lugar da média do extrato)."""

    def __init__(self, path: Path) -> None:
        self._file = JsonFile(path)

    def load(self) -> dict:
        data = self._file.read(dict)
        return {
            "grupos": dict(data.get("grupos", {})),
            "nao_fixas": list(data.get("nao_fixas", [])),
            "valores": dict(data.get("valores", {})),
            "mensal": dict(data.get("mensal", {})),
        }

    def _save(self, data: dict) -> None:
        body = {"grupos": dict(sorted(data["grupos"].items())), "nao_fixas": sorted(set(data["nao_fixas"]))}
        if data.get("valores"):
            body["valores"] = data["valores"]
        if data.get("mensal"):
            body["mensal"] = dict(sorted(data["mensal"].items()))
        self._file.write(body)

    def set_monthly(self, name: str, value: Decimal | None) -> None:
        """O valor de todo mês de uma despesa (None volta para a média do extrato)."""
        with _LOCK:
            data = self.load()
            if value is None:
                data["mensal"].pop(name, None)
            else:
                data["mensal"][name] = str(value)
            self._save(data)

    def hide(self, item_id: str, hidden: bool) -> None:
        with _LOCK:
            data = self.load()
            ids = set(data["nao_fixas"])
            (ids.add if hidden else ids.discard)(item_id)
            data["nao_fixas"] = list(ids)
            self._save(data)

    def group(self, payer_id: str, name: str | None) -> None:
        with _LOCK:
            data = self.load()
            if name:
                data["grupos"][payer_id] = name
                data["nao_fixas"] = [i for i in data["nao_fixas"] if i not in (payer_id, f"grupo:{name}")]
            else:
                data["grupos"].pop(payer_id, None)
            self._save(data)

    def rename(self, old: str, new: str, payer_ids: list[str]) -> None:
        """Renomeia uma despesa: todos os pagadores dela passam a apontar para o novo nome."""
        with _LOCK:
            data = self.load()
            for pid in payer_ids:
                data["grupos"][pid] = new
            data["nao_fixas"] = [f"grupo:{new}" if i == f"grupo:{old}" else i for i in data["nao_fixas"]]
            for key in ("valores", "mensal"):
                if old in data[key]:
                    data[key][new] = data[key].pop(old)
            self._save(data)
