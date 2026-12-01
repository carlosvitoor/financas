"""Contrato entre o back e as telas: a API precisa bater com contratos/api.json.

Se este teste falhar, a API mudou de formato. Se foi de propósito, rode
`python scripts/atualizar_contrato.py` e confira as telas que usam o que mudou;
o diff do contrato vai junto no PR.
"""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("atualizar_contrato", ROOT / "scripts" / "atualizar_contrato.py")
contract = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = contract
_spec.loader.exec_module(contract)


def test_api_matches_the_published_contract():
    expected = contract.CONTRACT.read_text(encoding="utf-8")
    current = contract.render(contract.current_contract())
    assert current == expected, (
        "A API mudou de formato em relação a contratos/api.json. Se foi de propósito, rode "
        "'python scripts/atualizar_contrato.py' e confira as telas afetadas."
    )
