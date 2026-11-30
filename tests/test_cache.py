import os
import time
from datetime import date
from pathlib import Path

from financas.core import filecache
from financas.core.snapshot import VersionedCache, data_version

from test_api import make_client


def test_data_version_changes_with_files_and_day_but_not_with_derived_cache(tmp_path):
    (tmp_path / "ponto").mkdir()
    (tmp_path / "cache").mkdir()
    f = tmp_path / "ponto" / "a.xlsx"
    f.write_bytes(b"1")
    v1 = data_version([tmp_path], date(2026, 11, 30))
    (tmp_path / "cache" / "x.pkl").write_bytes(b"parsed")         # cache de leitura não muda resultado
    (tmp_path / "ponto" / "b.tmp").write_bytes(b"meio gravado")   # gravação em andamento também não
    assert data_version([tmp_path], date(2026, 11, 30)) == v1
    assert data_version([tmp_path], date(2026, 12, 1)) != v1      # virou o dia
    f.write_bytes(b"22")
    assert data_version([tmp_path], date(2026, 11, 30)) != v1
    assert data_version([tmp_path / "nada"]) != data_version([tmp_path])


def test_versioned_cache_drops_everything_when_version_changes():
    cache = VersionedCache()
    calls = []
    make = lambda: calls.append(1) or len(calls)
    assert cache.compute("v1", "k", make) == 1
    assert cache.compute("v1", "k", make) == 1
    assert cache.compute("v2", "k", make) == 2
    cache.get("v3", "k")
    cache.put("v2", "k", 99)                     # resultado de uma versão velha não entra
    assert cache.get("v3", "k") is None


def test_api_answers_from_cache_until_a_data_file_changes(tmp_path):
    client = make_client(tmp_path)
    first = client.get("/api/banco-horas/resumo")
    assert first.status_code == 200 and "x-cache" not in first.headers
    # a 1ª leitura do ponto grava data/processado/ponto: a versão muda e a 2ª recalcula uma vez
    second = client.get("/api/banco-horas/resumo")
    again = client.get("/api/banco-horas/resumo")
    assert again.headers.get("x-cache") == "hit" and again.json() == second.json()

    sheet = next((tmp_path / "ponto").glob("*.xlsx"))
    later = time.time() + 5
    os.utime(sheet, (later, later))                                # você soltou uma versão nova
    assert "x-cache" not in client.get("/api/banco-horas/resumo").headers


def test_errors_are_not_cached_and_scripts_are_always_revalidated(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/api/explorar/fontes/nada").status_code == 404
    assert "x-cache" not in client.get("/api/explorar/fontes/nada").headers
    script = client.get("/assets/js/core/api.js")
    assert script.status_code == 200 and script.headers["cache-control"] == "no-cache"


def test_pdf_cache_survives_changes_outside_the_readers():
    root = Path(filecache.__file__).resolve().parents[1]
    affects = filecache._affects_reading
    assert affects(Path("modules/cartoes/readers/itau.py"))
    assert affects(Path("payslips/models.py"))
    assert affects(Path("core/readers.py"))
    assert not affects(Path("modules/explorar/domain.py"))
    assert not affects(Path("modules/salario/service.py"))
    assert (root / "core" / "readers.py").exists()                 # os caminhos listados existem de fato


def test_index_points_every_script_to_its_current_version(tmp_path):
    """Cada JS sai num endereço com a versão do arquivo: o navegador não mistura script novo com velho guardado."""
    import json
    import re

    html = make_client(tmp_path).get("/").text
    imports = json.loads(re.search(r'<script type="importmap">(.*?)</script>', html).group(1))["imports"]
    assert re.fullmatch(r"/assets/js/core/api\.js\?v=[0-9a-f]{10}", imports["/assets/js/core/api.js"])
    assert "/modules/explorar/page.js" in imports                     # o import() das telas também
    assert f'src="{imports["/assets/js/shell.js"]}"' in html
    assert re.search(r'href="/assets/css/base\.css\?v=[0-9a-f]{10}"', html)
