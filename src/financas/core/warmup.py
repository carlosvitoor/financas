"""Pré-carregamento: deixa todas as telas calculadas antes de você clicar.

Roda numa linha de execução em segundo plano, ao lado do servidor. Ao abrir o sistema, pede o resumo
de cada tela e cada fonte de "Monte sua visão" ao próprio servidor (que guarda as respostas). Depois,
a cada poucos segundos, confere se algum arquivo de dados mudou (ou o dia virou) e, se sim, recalcula
tudo de novo, para a próxima abertura de tela já sair pronta.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request

from .snapshot import data_version, watched_paths

log = logging.getLogger(__name__)
CHECK_EVERY = 10   # segundos entre uma conferência e outra (custa poucos milissegundos)


def _get(url: str, timeout: float = 120):
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - só o servidor local
        return json.loads(response.read() or b"null")


def warm(base: str) -> int:
    """Pede todas as telas ao servidor. Devolve quantas responderam."""
    done = 0
    paths = [f"/api/{m['id']}/resumo" for m in _get(f"{base}/api/modules") if m["id"] != "explorar"]
    try:
        paths += [f"/api/explorar/fontes/{s['id']}" for s in _get(f"{base}/api/explorar/fontes")]
    except (urllib.error.URLError, OSError):
        pass
    for path in paths:
        try:
            _get(base + path)
            done += 1
        except urllib.error.HTTPError:
            done += 1   # tela sem dados (ex.: pasta vazia): a resposta de erro também é rápida
        except (urllib.error.URLError, OSError) as error:
            log.debug("pré-carregamento falhou em %s: %s", path, error)
    return done


def start(settings, base: str) -> threading.Thread:
    def loop() -> None:
        for _ in range(120):   # espera o servidor subir
            try:
                _get(f"{base}/api/modules", timeout=2)
                break
            except (urllib.error.URLError, OSError):
                time.sleep(0.25)
        warmed = None
        while True:
            try:
                version = data_version(watched_paths(settings))
                if version != warmed:
                    started = time.monotonic()
                    count = warm(base)
                    # o próprio cálculo pode gravar dados processados (ponto): a versão vale a de depois
                    warmed = data_version(watched_paths(settings))
                    log.info("pré-carregadas %d telas em %.1fs", count, time.monotonic() - started)
            except Exception:  # noqa: BLE001 - o pré-carregamento nunca derruba o sistema
                log.debug("pré-carregamento falhou", exc_info=True)
            time.sleep(CHECK_EVERY)

    thread = threading.Thread(target=loop, name="pre-carregamento", daemon=True)
    thread.start()
    return thread
