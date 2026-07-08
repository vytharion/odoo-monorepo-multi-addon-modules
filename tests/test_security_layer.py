"""Static validation of the per-module security layer.

Step 5 introduces the Odoo security layer that ships alongside every
addon:

* A ``security/security.xml`` file that declares an ``ir.module.category``
  and per-module ``res.groups`` records. Each group's external id is
  namespaced by the addon that owns it (``library_core.group_library_user``,
  ``library_loans.group_library_loan_officer``) so two addons never
  collide in the global XML-ID registry, and downstream addons can imply
  upstream groups by their fully-qualified id.

* A ``security/ir.model.access.csv`` file that grants CRUD-per-group on
  the models the addon owns. ``model_id:id`` uses the ``model_<name>``
  auto-external-id Odoo generates for every registered model, and
  ``group_id:id`` points at either a group declared in the same addon
  or a group declared in a *depended* addon (never the reverse).

* ``ir.rule`` record rules that scope row visibility per group — the
  cheap smoke test in this article is "regular users see active records
  only, managers see archived too".

As with earlier steps we do not boot Odoo — the runtime lives in
Docker. We inspect the files on disk (XML with ElementTree, CSV with
the stdlib csv module) so pytest stays hermetic.
"""
import ast
import csv
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest


CORE_ADDON = "library_core"
LOANS_ADDON = "library_loans"

CORE_MODEL_XMLID = "library_core.model_library_book"
LOANS_MODEL_XMLID = "library_loans.model_library_loan"

CORE_USER_GROUP = "library_core.group_library_user"
CORE_MANAGER_GROUP = "library_core.group_library_manager"
LOANS_OFFICER_GROUP = "library_loans.group_library_loan_officer"

ACCESS_CSV_HEADER = (
    "id",
    "name",
    "model_id:id",
    "group_id:id",
    "perm_read",
    "perm_write",
    "perm_create",
    "perm_unlink",
)


@pytest.fixture(scope="session")
def core_root(repo_root: Path) -> Path:
    return repo_root / "addons" / CORE_ADDON


@pytest.fixture(scope="session")
def loans_root(repo_root: Path) -> Path:
    return repo_root / "addons" / LOANS_ADDON


@pytest.fixture(scope="session")
def core_manifest(core_root: Path) -> dict:
    return ast.literal_eval((core_root / "__manifest__.py").read_text())


@pytest.fixture(scope="session")
def loans_manifest(loans_root: Path) -> dict:
    return ast.literal_eval((loans_root / "__manifest__.py").read_text())


@pytest.fixture(scope="session")
def core_security_tree(core_root: Path) -> ET.ElementTree:
    return ET.parse(core_root / "security" / "security.xml")


@pytest.fixture(scope="session")
def loans_security_tree(loans_root: Path) -> ET.ElementTree:
    return ET.parse(loans_root / "security" / "security.xml")


@pytest.fixture(scope="session")
def core_access_rows(core_root: Path) -> list[dict]:
    return _read_csv(core_root / "security" / "ir.model.access.csv")


@pytest.fixture(scope="session")
def loans_access_rows(loans_root: Path) -> list[dict]:
    return _read_csv(loans_root / "security" / "ir.model.access.csv")


def test_core_ships_security_files(core_root: Path) -> None:
    assert (core_root / "security").is_dir()
    assert (core_root / "security" / "security.xml").is_file()
    assert (core_root / "security" / "ir.model.access.csv").is_file()


def test_loans_ships_security_files(loans_root: Path) -> None:
    assert (loans_root / "security").is_dir()
    assert (loans_root / "security" / "security.xml").is_file()
    assert (loans_root / "security" / "ir.model.access.csv").is_file()


def test_core_manifest_lists_security_data(core_manifest: dict) -> None:
    data = core_manifest["data"]
    assert "security/security.xml" in data, (
        "library_core must load its groups + record rules before the CSV "
        "grants access to those groups"
    )
    assert "security/ir.model.access.csv" in data


def test_loans_manifest_lists_security_data(loans_manifest: dict) -> None:
    data = loans_manifest["data"]
    assert "security/security.xml" in data
    assert "security/ir.model.access.csv" in data


def test_core_manifest_loads_xml_before_csv(core_manifest: dict) -> None:
    data = core_manifest["data"]
    xml_index = data.index("security/security.xml")
    csv_index = data.index("security/ir.model.access.csv")
    assert xml_index < csv_index, (
        "the CSV references groups declared in the XML; loading the CSV "
        "first would fail with 'group_library_user not found'"
    )


def test_loans_manifest_loads_xml_before_csv(loans_manifest: dict) -> None:
    data = loans_manifest["data"]
    xml_index = data.index("security/security.xml")
    csv_index = data.index("security/ir.model.access.csv")
    assert xml_index < csv_index


def test_core_access_csv_has_canonical_header(core_root: Path) -> None:
    header = _csv_header(core_root / "security" / "ir.model.access.csv")
    assert header == ACCESS_CSV_HEADER


def test_loans_access_csv_has_canonical_header(loans_root: Path) -> None:
    header = _csv_header(loans_root / "security" / "ir.model.access.csv")
    assert header == ACCESS_CSV_HEADER


def test_core_access_csv_targets_library_book(core_access_rows: list[dict]) -> None:
    models = {row["model_id:id"] for row in core_access_rows}
    assert models == {CORE_MODEL_XMLID}, (
        f"library_core's access CSV must only grant access to its own model "
        f"(library.book); found {models}"
    )


def test_core_access_csv_grants_user_and_manager(core_access_rows: list[dict]) -> None:
    groups = {row["group_id:id"] for row in core_access_rows}
    assert CORE_USER_GROUP in groups
    assert CORE_MANAGER_GROUP in groups


def test_core_user_grant_is_read_only(core_access_rows: list[dict]) -> None:
    row = _find_row(core_access_rows, group=CORE_USER_GROUP)
    assert row["perm_read"] == "1"
    assert row["perm_write"] == "0"
    assert row["perm_create"] == "0"
    assert row["perm_unlink"] == "0"


def test_core_manager_grant_is_full_crud(core_access_rows: list[dict]) -> None:
    row = _find_row(core_access_rows, group=CORE_MANAGER_GROUP)
    for perm in ("perm_read", "perm_write", "perm_create", "perm_unlink"):
        assert row[perm] == "1", f"manager must have {perm}=1"


def test_loans_access_csv_targets_library_loan(loans_access_rows: list[dict]) -> None:
    models = {row["model_id:id"] for row in loans_access_rows}
    assert models == {LOANS_MODEL_XMLID}, (
        f"library_loans's access CSV must only grant access to its own model "
        f"(library.loan); library.book is granted by library_core; found {models}"
    )


def test_loans_officer_grant_forbids_unlink(loans_access_rows: list[dict]) -> None:
    row = _find_row(loans_access_rows, group=LOANS_OFFICER_GROUP)
    assert row["perm_read"] == "1"
    assert row["perm_write"] == "1"
    assert row["perm_create"] == "1"
    assert row["perm_unlink"] == "0", (
        "officers must archive loans (soft delete) — never physically delete"
    )


def test_loans_manager_grant_reuses_core_manager_group(loans_access_rows: list[dict]) -> None:
    manager_rows = [
        row for row in loans_access_rows if row["group_id:id"] == CORE_MANAGER_GROUP
    ]
    assert manager_rows, (
        "library_loans must grant its manager access to library_core.group_library_manager "
        "(never redeclare a Manager group locally — that would create two Managers)"
    )


def test_access_csv_ids_are_unique_within_addon(
    core_access_rows: list[dict],
    loans_access_rows: list[dict],
) -> None:
    for label, rows in (("core", core_access_rows), ("loans", loans_access_rows)):
        ids = [row["id"] for row in rows]
        assert len(ids) == len(set(ids)), (
            f"duplicate access id in {label}: {ids}"
        )


def test_core_security_declares_module_category(core_security_tree: ET.ElementTree) -> None:
    ids = _record_ids(core_security_tree, model="ir.module.category")
    assert "module_category_library" in ids, (
        "library_core owns the shared 'Library' category so downstream addons "
        "can attach their groups to the same category without redeclaring it"
    )


def test_core_security_declares_user_and_manager_groups(
    core_security_tree: ET.ElementTree,
) -> None:
    ids = _record_ids(core_security_tree, model="res.groups")
    assert "group_library_user" in ids
    assert "group_library_manager" in ids


def test_core_manager_implies_core_user(core_security_tree: ET.ElementTree) -> None:
    record = _find_record(core_security_tree, record_id="group_library_manager")
    implied = _implied_group_refs(record)
    assert CORE_USER_GROUP in implied, (
        f"Manager must imply library_core.group_library_user so managers "
        f"inherit read access without a second CSV row; implied_ids={implied}"
    )


def test_core_user_implies_base_group_user(core_security_tree: ET.ElementTree) -> None:
    record = _find_record(core_security_tree, record_id="group_library_user")
    implied = _implied_group_refs(record)
    assert "base.group_user" in implied, (
        "the library user role must imply base.group_user so anyone assigned "
        "the role automatically becomes an internal user"
    )


def test_loans_security_declares_loan_officer_group(
    loans_security_tree: ET.ElementTree,
) -> None:
    ids = _record_ids(loans_security_tree, model="res.groups")
    assert "group_library_loan_officer" in ids


def test_loans_officer_implies_core_user(loans_security_tree: ET.ElementTree) -> None:
    record = _find_record(loans_security_tree, record_id="group_library_loan_officer")
    implied = _implied_group_refs(record)
    assert CORE_USER_GROUP in implied, (
        "the loan officer role must imply library_core.group_library_user — "
        "this is the cross-addon group composition the manifest depends chain unlocks"
    )


def test_loans_does_not_redeclare_module_category(
    loans_security_tree: ET.ElementTree,
) -> None:
    ids = _record_ids(loans_security_tree, model="ir.module.category")
    assert "module_category_library" not in ids, (
        "the Library module category is owned by library_core; redeclaring it "
        "in library_loans would race with the upstream copy at install time"
    )


def test_loans_does_not_redeclare_core_groups(loans_security_tree: ET.ElementTree) -> None:
    ids = _record_ids(loans_security_tree, model="res.groups")
    assert "group_library_user" not in ids, (
        "the library user group is owned by library_core; downstream addons "
        "reference it by fully-qualified xmlid, never redeclare it"
    )
    assert "group_library_manager" not in ids


def test_loans_groups_reference_core_module_category(
    loans_security_tree: ET.ElementTree,
) -> None:
    record = _find_record(loans_security_tree, record_id="group_library_loan_officer")
    category_ref = _field_ref(record, field_name="category_id")
    assert category_ref == "library_core.module_category_library", (
        f"loan officer must attach to library_core.module_category_library so "
        f"all library roles land on the same settings-page row; got {category_ref}"
    )


def test_core_security_declares_book_record_rules(core_security_tree: ET.ElementTree) -> None:
    ids = _record_ids(core_security_tree, model="ir.rule")
    assert "rule_library_book_user_active_only" in ids
    assert "rule_library_book_manager_all" in ids


def test_core_user_rule_restricts_to_active_records(
    core_security_tree: ET.ElementTree,
) -> None:
    record = _find_record(
        core_security_tree, record_id="rule_library_book_user_active_only"
    )
    domain = _field_text(record, field_name="domain_force")
    assert "active" in domain, (
        f"the user rule must filter on the mixin's `active` field; got {domain!r}"
    )


def test_core_manager_rule_is_unrestricted(core_security_tree: ET.ElementTree) -> None:
    record = _find_record(core_security_tree, record_id="rule_library_book_manager_all")
    domain = _field_text(record, field_name="domain_force")
    assert domain.strip() == "[(1, '=', 1)]", (
        f"the manager rule must be an unrestricted domain; got {domain!r}"
    )


def test_loans_security_declares_loan_record_rules(
    loans_security_tree: ET.ElementTree,
) -> None:
    ids = _record_ids(loans_security_tree, model="ir.rule")
    assert "rule_library_loan_officer_active" in ids
    assert "rule_library_loan_manager_all" in ids


def test_loans_officer_rule_binds_to_officer_group(
    loans_security_tree: ET.ElementTree,
) -> None:
    record = _find_record(
        loans_security_tree, record_id="rule_library_loan_officer_active"
    )
    groups = _rule_group_refs(record)
    assert LOANS_OFFICER_GROUP in groups, (
        f"the officer rule must bind to the officer group; got {groups}"
    )


def test_loans_manager_rule_reuses_core_manager_group(
    loans_security_tree: ET.ElementTree,
) -> None:
    record = _find_record(
        loans_security_tree, record_id="rule_library_loan_manager_all"
    )
    groups = _rule_group_refs(record)
    assert CORE_MANAGER_GROUP in groups, (
        "the manager rule on library.loan reuses library_core.group_library_manager — "
        "there is exactly one Manager role across the whole library stack"
    )


def test_security_xml_files_are_marked_noupdate(
    core_security_tree: ET.ElementTree,
    loans_security_tree: ET.ElementTree,
) -> None:
    for label, tree in (("core", core_security_tree), ("loans", loans_security_tree)):
        data_elements = tree.getroot().findall("data")
        assert data_elements, f"{label} security.xml must have a <data> wrapper"
        for data in data_elements:
            assert data.get("noupdate") == "1", (
                f"{label} security.xml <data> block must be noupdate='1' so an "
                f"admin editing a group in the UI is not overwritten on module upgrade"
            )


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def _csv_header(path: Path) -> tuple:
    with path.open(newline="") as handle:
        reader = csv.reader(handle)
        return tuple(next(reader))


def _find_row(rows: list[dict], *, group: str) -> dict:
    for row in rows:
        if row["group_id:id"] == group:
            return row
    raise AssertionError(f"no CSV row for group {group!r}")


def _record_ids(tree: ET.ElementTree, *, model: str) -> set[str]:
    ids: set[str] = set()
    for record in tree.getroot().iter("record"):
        if record.get("model") == model:
            ids.add(record.get("id", ""))
    return ids


def _find_record(tree: ET.ElementTree, *, record_id: str) -> ET.Element:
    for record in tree.getroot().iter("record"):
        if record.get("id") == record_id:
            return record
    raise AssertionError(f"no <record id={record_id!r}> in security.xml")


def _implied_group_refs(record: ET.Element) -> set[str]:
    for field in record.findall("field"):
        if field.get("name") != "implied_ids":
            continue
        expression = field.get("eval") or ""
        return _extract_ref_targets(expression)
    return set()


def _rule_group_refs(record: ET.Element) -> set[str]:
    for field in record.findall("field"):
        if field.get("name") != "groups":
            continue
        expression = field.get("eval") or ""
        return _extract_ref_targets(expression)
    return set()


def _extract_ref_targets(expression: str) -> set[str]:
    targets: set[str] = set()
    remaining = expression
    marker = "ref("
    while marker in remaining:
        _, _, remaining = remaining.partition(marker)
        target, _, remaining = remaining.partition(")")
        cleaned = target.strip().strip("'").strip('"')
        if cleaned:
            targets.add(cleaned)
    return targets


def _field_ref(record: ET.Element, *, field_name: str) -> str:
    for field in record.findall("field"):
        if field.get("name") == field_name:
            return field.get("ref", "")
    return ""


def _field_text(record: ET.Element, *, field_name: str) -> str:
    for field in record.findall("field"):
        if field.get("name") == field_name:
            return field.text or ""
    return ""
