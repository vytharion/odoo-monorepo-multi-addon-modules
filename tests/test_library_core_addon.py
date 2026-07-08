"""Static validation of the first addon module.

We do not import Odoo here; the runtime lives in Docker. Instead we
inspect the addon on disk: manifest is a Python literal, and the base
model is parsed as an AST to confirm _name / _description are declared.
"""
import ast
from pathlib import Path

import pytest


ADDON_NAME = "library_core"
MODEL_NAME = "library.book"
REQUIRED_MANIFEST_KEYS = (
    "name",
    "version",
    "license",
    "author",
    "depends",
    "installable",
)


@pytest.fixture(scope="session")
def addon_root(repo_root: Path) -> Path:
    return repo_root / "addons" / ADDON_NAME


@pytest.fixture(scope="session")
def manifest(addon_root: Path) -> dict:
    return ast.literal_eval((addon_root / "__manifest__.py").read_text())


@pytest.fixture(scope="session")
def model_module(addon_root: Path) -> ast.Module:
    return ast.parse((addon_root / "models" / "library_book.py").read_text())


def test_addon_dir_layout(addon_root: Path) -> None:
    assert addon_root.is_dir(), f"missing addon directory: {addon_root}"
    assert (addon_root / "__init__.py").is_file()
    assert (addon_root / "__manifest__.py").is_file()
    assert (addon_root / "models" / "__init__.py").is_file()


def test_manifest_declares_required_keys(manifest: dict) -> None:
    missing = [key for key in REQUIRED_MANIFEST_KEYS if key not in manifest]
    assert not missing, f"manifest missing required keys: {missing}"


def test_manifest_targets_odoo_19_series(manifest: dict) -> None:
    version = manifest["version"]
    assert version.startswith("19."), f"expected 19.x version, got {version!r}"


def test_manifest_depends_on_base(manifest: dict) -> None:
    depends = manifest["depends"]
    assert isinstance(depends, list)
    assert "base" in depends, "every leaf addon must depend on base"


def test_addon_is_installable(manifest: dict) -> None:
    assert manifest["installable"] is True


def test_addon_uses_lgpl3_license(manifest: dict) -> None:
    assert manifest["license"] == "LGPL-3"


def test_addon_init_imports_models(addon_root: Path) -> None:
    text = (addon_root / "__init__.py").read_text()
    assert "from . import models" in text


def test_models_init_imports_library_book(addon_root: Path) -> None:
    models_init = (addon_root / "models" / "__init__.py").read_text()
    assert "library_book" in models_init


def test_base_model_declares_expected_name(model_module: ast.Module) -> None:
    class_names = _class_underscore_values(model_module, "_name")
    assert MODEL_NAME in class_names, (
        f"expected a class with _name == {MODEL_NAME!r}; found {class_names}"
    )


def test_base_model_declares_description(model_module: ast.Module) -> None:
    descriptions = _class_underscore_values(model_module, "_description")
    assert descriptions, "library.book must declare a non-empty _description"
    assert all(desc.strip() for desc in descriptions)


def test_base_model_inherits_models_Model(model_module: ast.Module) -> None:
    bases = _class_base_labels(model_module)
    assert "models.Model" in bases, (
        f"library.book must subclass models.Model; found bases: {bases}"
    )


def _class_underscore_values(module: ast.Module, attr: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(module):
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            value = _string_assignment_value(stmt, attr)
            if value is not None:
                found.append(value)
    return found


def _string_assignment_value(stmt: ast.stmt, attr: str) -> str | None:
    if not isinstance(stmt, ast.Assign):
        return None
    if len(stmt.targets) != 1:
        return None
    target = stmt.targets[0]
    if not isinstance(target, ast.Name) or target.id != attr:
        return None
    if not isinstance(stmt.value, ast.Constant):
        return None
    if not isinstance(stmt.value.value, str):
        return None
    return stmt.value.value


def _class_base_labels(module: ast.Module) -> list[str]:
    labels: list[str] = []
    for node in ast.walk(module):
        if not isinstance(node, ast.ClassDef):
            continue
        for base in node.bases:
            labels.append(_dotted_name(base))
    return labels


def _dotted_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_dotted_name(node.value)}.{node.attr}"
    return ""
