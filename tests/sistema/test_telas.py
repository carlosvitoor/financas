"""Cada tela do menu tem o script no front, na pasta do pacote que é dono dela."""

import pytest

from financas.settings import PROJECT_ROOT
from financas.telas import MODULES

WEB = PROJECT_ROOT / "web"


@pytest.mark.parametrize("module", MODULES, ids=lambda m: m.id)
def test_screen_script_lives_in_its_subject_folder(module):
    owner = {route.endpoint.__module__.split(".")[1] for route in module.router.routes}
    assert owner == {module.subject}, f"{module.id}: rotas em {owner}, mas a tela diz ser de {module.subject}"
    assert (WEB / module.page.lstrip("/")).is_file(), f"falta {module.page}"


def test_screens_do_not_import_other_screens():
    """O que mais de uma tela usa fica em web/assets/js/core; assim uma tela de um assunto não prende outro."""
    wrong = [
        str(p.relative_to(WEB))
        for p in (WEB / "telas").rglob("*.js")
        if "/telas/" in p.read_text(encoding="utf-8") or "../" in p.read_text(encoding="utf-8")
    ]
    assert not wrong, "Tela importando outra tela:\n" + "\n".join(wrong)


def test_every_script_folder_is_a_screen():
    """Nenhuma pasta de tela órfã: toda web/telas/<assunto>/<id> corresponde a uma tela do menu."""
    pages = {p.parent.relative_to(WEB / "telas").as_posix() for p in (WEB / "telas").glob("*/*/page.js")}
    assert pages == {f"{m.subject}/{m.id}" for m in MODULES}
