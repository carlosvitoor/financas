"""Regras de arquitetura, conferidas a cada execução dos testes.

O sistema é dividido em ASSUNTOS (`financas/trabalho`, `financas/gastos`, `financas/mercado_livre` e `financas/revenda`) e na
camada de ANÁLISE que os junta (`financas/analise`), apoiados numa infraestrutura comum (`financas/core`,
configuração, contexto e API do sistema). `app.py`, `telas.py` e os `__main__` só montam o sistema.

1. A infraestrutura comum não conhece nenhum assunto nem a análise (nem telas, nem regras).
2. Um assunto não usa outro assunto nem a análise: o que cruza assuntos mora na análise.
3. Fora de um assunto (ou da análise), ele só é alcançado pela porta de entrada: `financas.<pacote>.api`.
4. Dentro de um assunto e dentro da análise, uma área só usa outra pela porta dela (`<área>/api.py`),
   e nada privado (nome começando com "_") atravessa de uma área para outra.
5. As dependências entre áreas não fazem ciclo (A usa B que usa A).
6. Leitores de documento ficam em pastas `readers/` e são descobertos sozinhos (ninguém os importa um a um).
"""

from __future__ import annotations

import ast
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import financas

ROOT = Path(financas.__file__).parent
SUBJECTS = ("trabalho", "gastos", "mercado_livre", "revenda")  # pacotes de assunto
ANALYSIS = "analise"  # camada que junta os assuntos
SUBJECT_CONTAINERS = (ANALYSIS, *SUBJECTS)  # pastas cujas subpastas são áreas (módulos)
# Montagem do sistema completo: `telas.py` reúne as portas; Entradas x Saídas e Monte sua visão o leem
# (import tardio) para achar as telas que publicam fluxos e tabelas.
COMPOSITION = ("app", "telas", "__main__")
INFRASTRUCTURE = ("core", "api", "context", "settings")  # app.py/__main__ montam o sistema: juntam os assuntos


@dataclass(frozen=True)
class Import:
    source: tuple[str, ...]  # ("trabalho", "salario", "router") — caminho do arquivo dentro de financas
    target: tuple[str, ...]  # ("modules", "conta", "api") — módulo importado dentro de financas
    names: tuple[str, ...]
    path: Path

    def __str__(self) -> str:
        return f"{self.path.relative_to(ROOT)} -> financas.{'.'.join(self.target)}"


def _resolve(node: ast.ImportFrom, package: list[str]) -> list[str] | None:
    if node.level:
        base = package[: len(package) - (node.level - 1)]
        return base + (node.module.split(".") if node.module else [])
    parts = (node.module or "").split(".")
    return parts[1:] if parts[0] == "financas" else None


def _imports() -> list[Import]:
    found = []
    for path in ROOT.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).with_suffix("").parts
        package = list(rel[:-1])
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (target := _resolve(node, package)):
                found.append(Import(rel, tuple(target), tuple(a.name for a in node.names), path))
    return found


def _area(parts: tuple[str, ...]) -> tuple[str, str] | None:
    """("trabalho", "salario", ...) -> ("trabalho", "salario"); fora de assunto -> None."""
    if len(parts) >= 2 and parts[0] in SUBJECT_CONTAINERS and (ROOT / parts[0] / parts[1]).is_dir():  # noqa: PLR2004
        return parts[0], parts[1]
    return None


def test_infrastructure_does_not_know_any_subject():
    wrong = [str(i) for i in _imports() if i.source[0] in INFRASTRUCTURE and i.target[0] in SUBJECT_CONTAINERS]
    allowed = {"core/modules.py"}  # o contrato ModuleSpec só referencia tipos em TYPE_CHECKING
    wrong = [w for w in wrong if not any(w.startswith(a.replace("/", "\\")) or w.startswith(a) for a in allowed)]
    assert not wrong, "A infraestrutura comum não pode depender de um assunto:\n" + "\n".join(wrong)


def test_subjects_do_not_use_other_subjects():
    wrong = [
        str(i)
        for i in _imports()
        if i.source[0] in SUBJECTS and i.target[0] in SUBJECT_CONTAINERS and i.target[0] != i.source[0]
    ]
    assert not wrong, "Um assunto não pode usar outro (publique dados ou use a camada que junta):\n" + "\n".join(wrong)


def test_subjects_are_reached_only_through_their_api():
    wrong = [
        str(i)
        for i in _imports()
        if i.target[0] in SUBJECT_CONTAINERS and i.source[0] != i.target[0] and i.target[1:] != ("api",)
    ]
    assert not wrong, "Fora do assunto (ou da análise), use só financas.<pacote>.api:\n" + "\n".join(wrong)


def test_only_the_composition_knows_the_whole_system():
    """Só a montagem (app, telas, __main__) e a análise conhecem `financas.telas`; nenhum assunto."""
    wrong = [
        str(i)
        for i in _imports()
        if i.target[0] == "telas" and i.source[0] not in (*COMPOSITION, ANALYSIS) and i.source[0] != "telas"
    ]
    assert not wrong, "Só a montagem do sistema usa financas.telas:\n" + "\n".join(wrong)


def test_areas_talk_only_through_their_api():
    wrong = []
    for i in _imports():
        source, target = _area(i.source), _area(i.target)
        same_container = source and target and source[0] == target[0]
        if same_container and source != target and i.target[2:] != ("api",):
            wrong.append(str(i))
    assert not wrong, "Use o api.py da outra área:\n" + "\n".join(wrong)


def test_nothing_private_crosses_areas():
    wrong = [
        f"{i}: {name}"
        for i in _imports()
        if _area(i.source) and _area(i.target) and _area(i.source) != _area(i.target)
        for name in i.names
        if name.startswith("_")
    ]
    assert not wrong, "Nome privado usado por outra área:\n" + "\n".join(wrong)


def test_area_dependencies_have_no_cycles():
    graph = defaultdict(set)
    for i in _imports():
        source, target = _area(i.source), _area(i.target)
        if source and target and source != target:
            graph[source].add(target)

    def visit(node, trail):
        if node in trail:
            cycle = [*trail[trail.index(node) :], node]
            raise AssertionError("Ciclo entre áreas: " + " -> ".join("/".join(n) for n in cycle))
        for nxt in graph[node]:
            visit(nxt, [*trail, node])

    for area in list(graph):
        visit(area, [])


def test_readers_are_not_imported_one_by_one():
    """O sistema usa o registro (READERS); importar um leitor específico prenderia o código àquele banco/empresa."""
    wrong = [
        str(i) for i in _imports() if "readers" not in i.source and "readers" in i.target and i.target[-1] != "readers"
    ]
    assert not wrong, "Use o registro READERS em vez do leitor específico:\n" + "\n".join(wrong)
