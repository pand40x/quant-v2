"""Static guards for the modular-monolith boundaries documented in AGENTS.md."""
from __future__ import annotations

import ast
from pathlib import Path

APP_ROOT = Path(__file__).parents[1] / "app"


def _python_files() -> list[Path]:
    return sorted(APP_ROOT.rglob("*.py"))


def _is_persistence_boundary(path: Path) -> bool:
    relative = path.relative_to(APP_ROOT)
    return (
        path.name == "repository.py"
        or path.name == "models.py"
        or "models" in relative.parts
        or relative == Path("core/db.py")
    )


def test_odm_imports_stay_inside_persistence_boundaries():
    violations: list[str] = []
    for path in _python_files():
        if _is_persistence_boundary(path):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                imported = [node.module or ""]
            else:
                continue
            if any(name == "beanie" or name.startswith("pymongo") for name in imported):
                violations.append(str(path.relative_to(APP_ROOT)))
    assert violations == []


def test_raw_collection_access_stays_inside_repositories():
    violations: list[str] = []
    for path in _python_files():
        if _is_persistence_boundary(path):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if any(
            isinstance(node, ast.Attribute) and node.attr == "get_pymongo_collection"
            for node in ast.walk(tree)
        ):
            violations.append(str(path.relative_to(APP_ROOT)))
    assert violations == []


def test_domain_does_not_depend_on_core_or_modules():
    violations: list[str] = []
    for path in sorted((APP_ROOT / "domain").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                imported = [node.module or ""]
            else:
                continue
            if any(
                name.startswith("app.core") or name.startswith("app.modules")
                for name in imported
            ):
                violations.append(str(path.relative_to(APP_ROOT)))
    assert violations == []
