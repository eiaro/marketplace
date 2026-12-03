"""Guards for the layering rules in AGENTS.md section 3 and the Phase 0 no-write rule."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "marketplace"


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


FORBIDDEN = {
    "domain": (
        "httpx",
        "requests",
        "typer",
        "pydantic",
        "sqlite3",
        "marketplace.adapters",
        "marketplace.application",
        "marketplace.cli",
        "marketplace.config",
        "marketplace.runtime",
    ),
    "application": (
        "httpx",
        "requests",
        "typer",
        "sqlite3",
        "marketplace.adapters",
        "marketplace.cli",
    ),
}


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_imports(layer: str) -> None:
    violations = []
    for path in (SRC / layer).rglob("*.py"):
        for module in imported_modules(path):
            if any(module == f or module.startswith(f + ".") for f in FORBIDDEN[layer]):
                violations.append(f"{path.relative_to(SRC)} imports {module}")
    assert not violations, violations


WRITE_CALL = re.compile(r"\.(post|put|patch|delete)\(|method\s*=\s*['\"](POST|PUT|PATCH|DELETE)")


def test_phase0_source_contains_no_http_write_calls() -> None:
    offenders = [
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if WRITE_CALL.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders
