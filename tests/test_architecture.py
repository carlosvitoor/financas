"""Regras de arquitetura, conferidas a cada execução dos testes.

1. Um módulo (pasta em financas/modules) só usa outro pela porta de entrada dele: `<módulo>/api.py`.
2. Nada privado (nome começando com "_") atravessa de um módulo para outro.
3. As dependências entre módulos não fazem ciclo (A usa B que usa A).
4. Leitores de documento ficam em pastas `readers/` e são descobertos sozinhos (nenhum módulo os importa um a um).
"""

from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path

import financas

ROOT = Path(financas.__file__).parent
MODULES = ROOT / "modules"
NAMES = {p.name for p in MODULES.iterdir() if p.is_dir() and (p / "__init__.py").exists()}


def _imports():
    """(módulo de origem, arquivo, módulo alvo, submódulo alvo, nomes importados)."""
    for path in MODULES.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).with_suffix("").parts  # ("modules", "conta", "service")
        if len(rel) < 3:
            continue  # modules/__init__.py, modules/base.py
        package = list(rel[:-1]) if path.name != "__init__.py" else list(rel[:-1])
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom):
                continue
            if node.level:
                base = package[: len(package) - (node.level - 1)]
                target = base + (node.module.split(".") if node.module else [])
            else:
                target = node.module.split(".")
                if target[:1] != ["financas"]:
                    continue
                target = target[1:]
            if len(target) >= 2 and target[0] == "modules" and target[1] in NAMES and target[1] != rel[1]:
                yield rel[1], path, target[1], target[2] if len(target) > 2 else "", [a.name for a in node.names]


def test_modules_talk_only_through_their_api():
    wrong = [f"{p.relative_to(ROOT)} -> {t}.{sub or '__init__'}" for _, p, t, sub, _ in _imports() if sub != "api"]
    assert not wrong, "Use o api.py do outro módulo:\n" + "\n".join(wrong)


def test_nothing_private_crosses_modules():
    wrong = [f"{p.relative_to(ROOT)}: {n}" for _, p, _, _, names in _imports() for n in names if n.startswith("_")]
    assert not wrong, "Nome privado usado por outro módulo:\n" + "\n".join(wrong)


def test_module_dependencies_have_no_cycles():
    graph = defaultdict(set)
    for source, _, target, _, _ in _imports():
        graph[source].add(target)

    def visit(node, trail):
        if node in trail:
            raise AssertionError("Ciclo entre módulos: " + " -> ".join([*trail[trail.index(node) :], node]))
        for nxt in graph[node]:
            visit(nxt, [*trail, node])

    for module in list(graph):
        visit(module, [])


def test_readers_are_not_imported_one_by_one():
    """O sistema usa o registro (READERS); importar um leitor específico prenderia o código àquele banco/empresa."""
    wrong = []
    for path in ROOT.rglob("*.py"):
        if "__pycache__" in path.parts or "readers" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and ".readers." in f".{node.module}."
                and not node.module.endswith("readers")
            ):
                wrong.append(f"{path.relative_to(ROOT)}: from {'.' * node.level}{node.module}")
    assert not wrong, "Use o registro READERS em vez do leitor específico:\n" + "\n".join(wrong)
