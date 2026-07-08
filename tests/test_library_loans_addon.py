"""Static validation of the second addon module (library_loans).

Step 3 introduces a second addon that must depend on library_core via
its manifest. As with test_library_core_addon.py, we do not boot Odoo
here — the runtime lives in Docker. Instead we inspect files on disk:
the manifest is parsed as a Python literal, and the loan model is
parsed as an AST to confirm the cross-addon Many2one wiring.
"""
import ast
from pathlib import Path

import pytest


ADDON_NAME = "library_loans"
MODEL_NAME = "library.loan"
DEPENDED_ADDON = "library_core"
FOREIGN_MODEL = "library.book"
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
    return ast.parse((addon_root / "models" / "library_loan.py").read_text())


@pytest.fixture(scope="session")
def core_manifest(repo_root: Path) -> dict:
    text = (repo_root / "addons" / DEPENDED_ADDON / "__manifest__.py").read_text()
    return ast.literal_eval(text)


def test_addon_dir_layout(addon_root: Path) -> None:
    assert addon_root.is_dir(), f"missing addon directory: {addon_root}"
    assert (addon_root / "__init__.py").is_file()
    assert (addon_root / "__manifest__.py").is_file()
    assert (addon_root / "models" / "__init__.py").is_file()
    assert (addon_root / "models" / "library_loan.py").is_file()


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


def test_manifest_depends_on_library_core(manifest: dict) -> None:
    depends = manifest["depends"]
    assert DEPENDED_ADDON in depends, (
        f"library_loans must declare {DEPENDED_ADDON!r} in its manifest depends; "
        f"got {depends!r}"
    )


def test_manifest_depends_lists_core_after_base(manifest: dict) -> None:
    depends = manifest["depends"]
    assert depends.index("base") < depends.index(DEPENDED_ADDON), (
        "convention: list 'base' before higher-level addons in depends"
    )


def test_addon_is_installable(manifest: dict) -> None:
    assert manifest["installable"] is True


def test_addon_uses_lgpl3_license(manifest: dict) -> None:
    assert manifest["license"] == "LGPL-3"


def test_addon_is_not_auto_install(manifest: dict) -> None:
    assert manifest["auto_install"] is False, (
        "library_loans is not infrastructure — do not auto-install it "
        "just because library_core is present"
    )


def test_addon_init_imports_models(addon_root: Path) -> None:
    text = (addon_root / "__init__.py").read_text()
    assert "from . import models" in text


def test_models_init_imports_library_loan(addon_root: Path) -> None:
    models_init = (addon_root / "models" / "__init__.py").read_text()
    assert "library_loan" in models_init


def test_loan_model_declares_expected_name(model_module: ast.Module) -> None:
    class_names = _class_underscore_values(model_module, "_name")
    assert MODEL_NAME in class_names, (
        f"expected a class with _name == {MODEL_NAME!r}; found {class_names}"
    )


def test_loan_model_declares_description(model_module: ast.Module) -> None:
    descriptions = _class_underscore_values(model_module, "_description")
    assert descriptions, "library.loan must declare a non-empty _description"
    assert all(desc.strip() for desc in descriptions)


def test_loan_model_inherits_models_Model(model_module: ast.Module) -> None:
    bases = _class_base_labels(model_module)
    assert "models.Model" in bases, (
        f"library.loan must subclass models.Model; found bases: {bases}"
    )


def test_loan_model_has_many2one_to_library_book(model_module: ast.Module) -> None:
    many2one_targets = _many2one_comodels(model_module)
    assert FOREIGN_MODEL in many2one_targets, (
        f"library.loan must reference {FOREIGN_MODEL!r} via a Many2one; "
        f"found Many2one targets: {many2one_targets}"
    )


def test_book_reference_field_is_required(model_module: ast.Module) -> None:
    kwargs = _many2one_field_kwargs(model_module, FOREIGN_MODEL)
    assert kwargs.get("required") is True, (
        "the book_id Many2one on library.loan should be required=True — a loan "
        "without a book is meaningless"
    )


def test_book_reference_field_has_ondelete_restrict(model_module: ast.Module) -> None:
    kwargs = _many2one_field_kwargs(model_module, FOREIGN_MODEL)
    assert kwargs.get("ondelete") == "restrict", (
        "deleting a library.book while loans still reference it would strand "
        "history; ondelete='restrict' is the safe default"
    )


def test_loan_state_selection_covers_lifecycle(model_module: ast.Module) -> None:
    state_options = _selection_options(model_module, "state")
    expected = {"draft", "borrowed", "returned"}
    missing = expected - state_options
    assert not missing, (
        f"library.loan state selection is missing lifecycle values: {missing}"
    )


def test_core_manifest_does_not_depend_on_loans(core_manifest: dict) -> None:
    depends = core_manifest["depends"]
    assert ADDON_NAME not in depends, (
        "dependency direction must be library_loans -> library_core, never "
        "the reverse; otherwise you get an import cycle at install time"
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


def _many2one_comodels(module: ast.Module) -> list[str]:
    comodels: list[str] = []
    for call in _field_calls(module, "Many2one"):
        comodel = _string_kwarg(call, "comodel_name")
        if comodel is None and call.args:
            comodel = _string_literal(call.args[0])
        if comodel is not None:
            comodels.append(comodel)
    return comodels


def _many2one_field_kwargs(module: ast.Module, comodel: str) -> dict:
    for call in _field_calls(module, "Many2one"):
        target = _string_kwarg(call, "comodel_name")
        if target is None and call.args:
            target = _string_literal(call.args[0])
        if target != comodel:
            continue
        return _literal_kwargs(call)
    return {}


def _selection_options(module: ast.Module, field_name: str) -> set[str]:
    for stmt in _class_assignments(module):
        if not _is_named_assignment(stmt, field_name):
            continue
        call = stmt.value
        if not _is_field_call(call, "Selection"):
            continue
        options = _selection_literal(call)
        if options is not None:
            return options
    return set()


def _selection_literal(call: ast.Call) -> set[str] | None:
    selection_node = _kwarg_node(call, "selection")
    if selection_node is None and call.args:
        selection_node = call.args[0]
    if selection_node is None:
        return None
    if not isinstance(selection_node, (ast.List, ast.Tuple)):
        return None
    values: set[str] = set()
    for element in selection_node.elts:
        key = _selection_key(element)
        if key is not None:
            values.add(key)
    return values


def _selection_key(element: ast.expr) -> str | None:
    if not isinstance(element, ast.Tuple):
        return None
    if not element.elts:
        return None
    return _string_literal(element.elts[0])


def _field_calls(module: ast.Module, field_name: str) -> list[ast.Call]:
    calls: list[ast.Call] = []
    for stmt in _class_assignments(module):
        if not isinstance(stmt.value, ast.Call):
            continue
        if _is_field_call(stmt.value, field_name):
            calls.append(stmt.value)
    return calls


def _class_assignments(module: ast.Module) -> list[ast.Assign]:
    assigns: list[ast.Assign] = []
    for node in ast.walk(module):
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            if isinstance(stmt, ast.Assign):
                assigns.append(stmt)
    return assigns


def _is_named_assignment(stmt: ast.Assign, name: str) -> bool:
    if len(stmt.targets) != 1:
        return False
    target = stmt.targets[0]
    return isinstance(target, ast.Name) and target.id == name


def _is_field_call(node: ast.expr, field_name: str) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if not isinstance(func, ast.Attribute):
        return False
    return func.attr == field_name and _dotted_name(func.value).endswith("fields")


def _string_kwarg(call: ast.Call, name: str) -> str | None:
    node = _kwarg_node(call, name)
    if node is None:
        return None
    return _string_literal(node)


def _kwarg_node(call: ast.Call, name: str) -> ast.expr | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _string_literal(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _literal_kwargs(call: ast.Call) -> dict:
    kwargs: dict = {}
    for kw in call.keywords:
        if kw.arg is None:
            continue
        value = _literal_value(kw.value)
        if value is not _SENTINEL:
            kwargs[kw.arg] = value
    return kwargs


_SENTINEL = object()


def _literal_value(node: ast.expr):
    if isinstance(node, ast.Constant):
        return node.value
    return _SENTINEL
