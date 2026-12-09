"""core/ imports the standard library only, and has no import cycle."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "core"
MODULES = sorted(path.stem for path in CORE.glob("*.py"))
REPO_PACKAGES = {
    "api",
    "automation",
    "backup",
    "conversations",
    "core",
    "data",
    "devices",
    "evaluation",
    "files",
    "intelligence",
    "knowledge",
    "memory",
    "model",
    "monitoring",
    "native_ecosystem",
    "network",
    "penguin",
    "privacy",
    "runtime",
    "scripts",
    "security",
    "storage",
    "tasks",
    "tests",
    "tools",
    "voice",
}


def imported_names(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.append(node.module)
    return names


def test_the_core_package_has_the_expected_modules():
    assert MODULES == [
        "__init__",
        "clock",
        "constants",
        "context",
        "errors",
        "events",
        "identifiers",
        "interfaces",
        "result",
    ]


@pytest.mark.parametrize("module", MODULES)
def test_every_import_is_from_the_standard_library(module):
    for name in imported_names(CORE / f"{module}.py"):
        top = name.split(".")[0]
        assert top in sys.stdlib_module_names, f"{module} imports {name}"


@pytest.mark.parametrize("module", MODULES)
def test_no_core_module_imports_another_repository_package(module):
    for name in imported_names(CORE / f"{module}.py"):
        top = name.split(".")[0]
        assert top not in REPO_PACKAGES - {"core"}, f"{module} imports {name}"


def test_the_import_graph_has_no_cycle():
    graph: dict[str, set[str]] = {}
    for module in MODULES:
        edges: set[str] = set()
        tree = ast.parse((CORE / f"{module}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level == 1 and node.module:
                    edges.add(node.module.split(".")[0])
                elif node.level == 0 and node.module == "core":
                    edges.update(alias.name for alias in node.names)
        graph[module] = {edge for edge in edges if edge in MODULES}

    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str, trail: tuple[str, ...]) -> None:
        if node in done:
            return
        assert node not in visiting, f"import cycle: {' -> '.join(trail + (node,))}"
        visiting.add(node)
        for edge in graph[node]:
            visit(edge, trail + (node,))
        visiting.discard(node)
        done.add(node)

    for module in MODULES:
        visit(module, ())


@pytest.mark.parametrize("module", MODULES)
def test_each_module_imports_first_in_a_fresh_interpreter(module):
    result = subprocess.run(
        [sys.executable, "-c", f"import core.{module}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_importing_core_loads_no_repository_package():
    script = (
        "import sys, core;"
        "loaded = sorted(name.split('.')[0] for name in sys.modules);"
        "print(' '.join(sorted(set(loaded))))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    loaded = set(result.stdout.split())
    assert loaded & (REPO_PACKAGES - {"core", "tests"}) == set()
