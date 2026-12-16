"""Mudar o settings.json muda o sistema sem reiniciar."""

import json
import os

from financas.context import AppContext
from financas.settings import Settings


def test_contexto_rele_a_configuracao_quando_o_arquivo_muda(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"plano": {"daily": 1000}}), encoding="utf-8")
    ctx = AppContext.build(Settings.load(path))
    ctx.singleton("servico", lambda: "velho")
    assert ctx.fresh().settings.plano.daily == 1000

    path.write_text(json.dumps({"plano": {"daily": 1500}}), encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))
    assert ctx.fresh().settings.plano.daily == 1500
    assert ctx.singleton("servico", lambda: "novo") == "novo"
