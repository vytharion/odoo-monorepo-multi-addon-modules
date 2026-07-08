"""Static validation of cross-addon model inheritance.

Step 4 introduces two flavors of inheritance that Odoo addons rely on to
share domain logic without duplicating code:

1. An abstract mixin declared in library_core (library.archivable.mixin)
   that both library.book and library.loan pull into their _inherit
   list. This is the classical "reusable behavior" pattern — no table,
   just shared fields and methods.

2. A concrete _inherit extension declared in library_loans that reopens
   library.book to add loan_ids / loan_count / active_loan_count.
   This is the canonical way one addon augments a model owned by
   another addon, and it only compiles at install time if the manifest
   depends chain is correct.

As with earlier steps we do not boot Odoo — the runtime lives in Docker.
We inspect the addons on disk via ast so the check is fast and hermetic.
"""
import ast
from pathlib import Path

import pytest


MIXIN_NAME = "library.archivable.mixin"
BOOK_MODEL = "library.book"
LOAN_MODEL = "library.loan"

CORE_ADDON = "library_core"
LOANS_ADDON = "library_loans"


@pytest.fixture(scope="session")
def core_root(repo_root: Path) -> Path:
    return repo_root / "addons" / CORE_ADDON


@pytest.fixture(scope="session")
def loans_root(repo_root: Path) -> Path:
    return repo_root / "addons" / LOANS_ADDON


@pytest.fixture(scope="session")
def core_mixins_module(core_root: Path) -> ast.Module:
    return ast.parse((core_root / "models" / "library_mixins.py").read_text())


@pytest.fixture(scope="session")
def core_book_module(core_root: Path) -> ast.Module:
    return ast.parse((core_root / "models" / "library_book.py").read_text())


@pytest.fixture(scope="session")
def loans_loan_module(loans_root: Path) -> ast.Module:
    return ast.parse((loans_root / "models" / "library_loan.py").read_text())


@pytest.fixture(scope="session")
def loans_book_module(loans_root: Path) -> ast.Module:
    return ast.parse((loans_root / "models" / "library_book.py").read_text())


def test_mixin_file_exists_in_library_core(core_root: Path) -> None:
    mixin_path = core_root / "models" / "library_mixins.py"
    assert mixin_path.is_file(), (
        "library_core must own the shared mixin so downstream addons can "
        "reach it through the manifest depends chain"
    )


def test_core_models_init_imports_mixin_before_book(core_root: Path) -> None:
    text = (core_root / "models" / "__init__.py").read_text()
    mixin_pos = text.find("library_mixins")
    book_pos = text.find("library_book")
    assert mixin_pos != -1, "library_mixins must be imported in models/__init__.py"
    assert book_pos != -1, "library_book must be imported in models/__init__.py"
    assert mixin_pos < book_pos, (
        "import order matters at module load time; the mixin's _name must "
        "register before library.book tries to _inherit it"
    )


def test_mixin_declares_expected_name(core_mixins_module: ast.Module) -> None:
    names = _class_underscore_values(core_mixins_module, "_name")
    assert MIXIN_NAME in names, (
        f"expected an abstract model with _name == {MIXIN_NAME!r}; found {names}"
    )


def test_mixin_declares_description(core_mixins_module: ast.Module) -> None:
    descriptions = _class_underscore_values(core_mixins_module, "_description")
    assert descriptions, "the archivable mixin must declare a non-empty _description"
    assert all(desc.strip() for desc in descriptions)


def test_mixin_subclasses_abstract_model(core_mixins_module: ast.Module) -> None:
    bases = _class_base_labels(core_mixins_module)
    assert "models.AbstractModel" in bases, (
        f"the archivable mixin must subclass models.AbstractModel so no table "
        f"is created for it; found bases: {bases}"
    )


def test_mixin_exposes_archive_helpers(core_mixins_module: ast.Module) -> None:
    method_names = _method_names(core_mixins_module)
    for expected in ("action_archive", "action_unarchive"):
        assert expected in method_names, (
            f"the shared mixin must expose {expected!r} so every consumer "
            f"gets identical archive semantics"
        )


def test_mixin_declares_active_field(core_mixins_module: ast.Module) -> None:
    assert _has_field(core_mixins_module, "active", "Boolean"), (
        "the mixin must own the `active` field so downstream models do not "
        "each redefine it"
    )


def test_book_inherits_mixin(core_book_module: ast.Module) -> None:
    inherit_values = _class_inherit_values(core_book_module)
    assert MIXIN_NAME in inherit_values, (
        f"library.book must pull in {MIXIN_NAME!r} through _inherit so archive "
        f"behavior lives in one place; found _inherit values: {inherit_values}"
    )


def test_loan_inherits_mixin(loans_loan_module: ast.Module) -> None:
    inherit_values = _class_inherit_values(loans_loan_module)
    assert MIXIN_NAME in inherit_values, (
        f"library.loan must pull in {MIXIN_NAME!r} through _inherit — the "
        f"whole point of a mixin is that both models share it. Found: "
        f"{inherit_values}"
    )


def test_book_no_longer_redeclares_active(core_book_module: ast.Module) -> None:
    assert not _has_field(core_book_module, "active", "Boolean"), (
        "library.book must not redeclare `active` locally now that the "
        "mixin owns it — otherwise the mixin becomes decorative"
    )


def test_loan_no_longer_redeclares_active(loans_loan_module: ast.Module) -> None:
    assert not _has_field(loans_loan_module, "active", "Boolean"), (
        "library.loan must not redeclare `active` locally now that the "
        "mixin owns it"
    )


def test_loans_addon_extends_book_via_inherit(loans_book_module: ast.Module) -> None:
    inherit_values = _class_inherit_values(loans_book_module)
    assert BOOK_MODEL in inherit_values, (
        f"library_loans must reopen {BOOK_MODEL!r} through _inherit to attach "
        f"loan-count fields to the catalog record; found _inherit values: "
        f"{inherit_values}"
    )


def test_loans_book_extension_has_no_new_name(loans_book_module: ast.Module) -> None:
    names = _class_underscore_values(loans_book_module, "_name")
    assert not names, (
        "an _inherit-only extension must NOT redeclare _name — doing so "
        "creates a brand new model instead of extending the existing one"
    )


def test_loans_book_extension_adds_loan_ids(loans_book_module: ast.Module) -> None:
    assert _has_field(loans_book_module, "loan_ids", "One2many"), (
        "the library.book extension must add a One2many `loan_ids` field so "
        "callers can walk from a book to its loan history"
    )


def test_loan_ids_targets_library_loan(loans_book_module: ast.Module) -> None:
    kwargs = _field_kwargs(loans_book_module, "loan_ids", "One2many")
    assert kwargs.get("comodel_name") == LOAN_MODEL, (
        f"loan_ids must target {LOAN_MODEL!r}; got {kwargs.get('comodel_name')!r}"
    )
    assert kwargs.get("inverse_name") == "book_id", (
        "loan_ids must use book_id as its inverse — that is the Many2one "
        "declared on library.loan back in step 3"
    )


def test_loans_book_extension_adds_loan_count(loans_book_module: ast.Module) -> None:
    assert _has_field(loans_book_module, "loan_count", "Integer"), (
        "the extension must expose an Integer `loan_count` computed field "
        "so views and reports can render totals without another query"
    )


def test_loan_count_is_computed(loans_book_module: ast.Module) -> None:
    kwargs = _field_kwargs(loans_book_module, "loan_count", "Integer")
    compute = kwargs.get("compute")
    assert isinstance(compute, str) and compute.startswith("_compute"), (
        f"loan_count must be a computed field; got compute={compute!r}"
    )


def test_loans_models_init_imports_book_extension(loans_root: Path) -> None:
    text = (loans_root / "models" / "__init__.py").read_text()
    assert "library_book" in text, (
        "library_loans/models/__init__.py must import library_book so the "
        "_inherit extension is registered when Odoo loads the addon"
    )


def test_loans_book_extension_file_exists(loans_root: Path) -> None:
    path = loans_root / "models" / "library_book.py"
    assert path.is_file(), (
        "the book extension must live in library_loans (not library_core) — "
        "the dependency direction is loans -> core, never the reverse"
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


def _class_inherit_values(module: ast.Module) -> list[str]:
    values: list[str] = []
    for node in ast.walk(module):
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            values.extend(_inherit_values_from_stmt(stmt))
    return values


def _inherit_values_from_stmt(stmt: ast.stmt) -> list[str]:
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
        return []
    target = stmt.targets[0]
    if not isinstance(target, ast.Name) or target.id != "_inherit":
        return []
    return _inherit_value_strings(stmt.value)


def _inherit_value_strings(node: ast.expr) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [
            element.value
            for element in node.elts
            if isinstance(element, ast.Constant) and isinstance(element.value, str)
        ]
    return []


def _string_assignment_value(stmt: ast.stmt, attr: str) -> str | None:
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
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


def _method_names(module: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(module):
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            if isinstance(stmt, ast.FunctionDef):
                names.add(stmt.name)
    return names


def _has_field(module: ast.Module, field_name: str, field_kind: str) -> bool:
    return _find_field_call(module, field_name, field_kind) is not None


def _field_kwargs(module: ast.Module, field_name: str, field_kind: str) -> dict:
    call = _find_field_call(module, field_name, field_kind)
    if call is None:
        return {}
    return _literal_kwargs(call)


def _find_field_call(module: ast.Module, field_name: str, field_kind: str) -> ast.Call | None:
    for node in ast.walk(module):
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            call = _matching_field_assignment(stmt, field_name, field_kind)
            if call is not None:
                return call
    return None


def _matching_field_assignment(stmt: ast.stmt, field_name: str, field_kind: str) -> ast.Call | None:
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
        return None
    target = stmt.targets[0]
    if not isinstance(target, ast.Name) or target.id != field_name:
        return None
    call = stmt.value
    if not isinstance(call, ast.Call):
        return None
    if not _is_field_call(call, field_kind):
        return None
    return call


def _is_field_call(node: ast.Call, field_name: str) -> bool:
    func = node.func
    if not isinstance(func, ast.Attribute):
        return False
    return func.attr == field_name and _dotted_name(func.value).endswith("fields")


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


def _dotted_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_dotted_name(node.value)}.{node.attr}"
    return ""
