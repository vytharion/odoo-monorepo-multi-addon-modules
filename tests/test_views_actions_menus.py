"""Static validation of the per-module UI layer.

Step 6 wires each addon's UX surface:

* ``library_core`` owns the ``Library`` top-level menu, the ``Catalog``
  sub-menu, the ``Books`` menuitem, and the tree/form/search views + the
  ``ir.actions.act_window`` those menus fire.
* ``library_loans`` inherits the shared menu root by external id
  (``library_core.menu_library_root``) — it never redeclares it. It adds
  its own ``Loans`` sub-menu, ``All Loans`` leaf, plus tree/form/search
  views on ``library.loan`` and an ``ir.actions.act_window`` for them.
* ``library_loans`` also ships *inherited* views on ``library.book``
  (``inherit_id`` = ``library_core.view_library_book_form`` /
  ``view_library_book_tree``) that surface the loan-count fields
  contributed in step 4. Those inherited views must NOT redefine the
  parent view's name; ``_name`` and ``inherit_id`` fully identify them.

As with earlier steps we do not boot Odoo. We parse the XML on disk
with ElementTree so pytest stays hermetic.
"""
import ast
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest


CORE_ADDON = "library_core"
LOANS_ADDON = "library_loans"

CORE_ROOT_MENU = "library_core.menu_library_root"
CORE_CATALOG_MENU = "library_core.menu_library_catalog"
CORE_BOOK_MENU = "library_core.menu_library_book"
LOANS_SECTION_MENU = "library_loans.menu_library_loans_section"
LOANS_LEAF_MENU = "library_loans.menu_library_loan"

CORE_BOOK_ACTION = "library_core.action_library_book"
LOANS_LOAN_ACTION = "library_loans.action_library_loan"

CORE_BOOK_FORM_VIEW = "library_core.view_library_book_form"
CORE_BOOK_TREE_VIEW = "library_core.view_library_book_tree"

CORE_USER_GROUP = "library_core.group_library_user"
LOANS_OFFICER_GROUP = "library_loans.group_library_loan_officer"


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
def core_book_views_tree(core_root: Path) -> ET.ElementTree:
    return ET.parse(core_root / "views" / "library_book_views.xml")


@pytest.fixture(scope="session")
def loans_loan_views_tree(loans_root: Path) -> ET.ElementTree:
    return ET.parse(loans_root / "views" / "library_loan_views.xml")


@pytest.fixture(scope="session")
def loans_book_views_tree(loans_root: Path) -> ET.ElementTree:
    return ET.parse(loans_root / "views" / "library_book_views.xml")


def test_core_ships_views_directory(core_root: Path) -> None:
    assert (core_root / "views").is_dir()
    assert (core_root / "views" / "library_book_views.xml").is_file()


def test_loans_ships_views_directory(loans_root: Path) -> None:
    assert (loans_root / "views").is_dir()
    assert (loans_root / "views" / "library_loan_views.xml").is_file()
    assert (loans_root / "views" / "library_book_views.xml").is_file()


def test_core_manifest_declares_book_views(core_manifest: dict) -> None:
    data = core_manifest["data"]
    assert "views/library_book_views.xml" in data


def test_loans_manifest_declares_loan_and_book_views(loans_manifest: dict) -> None:
    data = loans_manifest["data"]
    assert "views/library_loan_views.xml" in data
    assert "views/library_book_views.xml" in data


def test_core_manifest_loads_security_before_views(core_manifest: dict) -> None:
    data = core_manifest["data"]
    security_xml_index = data.index("security/security.xml")
    security_csv_index = data.index("security/ir.model.access.csv")
    views_index = data.index("views/library_book_views.xml")
    assert security_xml_index < views_index, (
        "views reference group xml-ids declared in security.xml; loading views "
        "first would fail with 'group_library_user not found'"
    )
    assert security_csv_index < views_index, (
        "menus & actions require ir.model.access rows to already exist so users "
        "opening the menu can actually read the target model"
    )


def test_loans_manifest_loads_security_before_views(loans_manifest: dict) -> None:
    data = loans_manifest["data"]
    security_xml_index = data.index("security/security.xml")
    security_csv_index = data.index("security/ir.model.access.csv")
    for view_file in ("views/library_loan_views.xml", "views/library_book_views.xml"):
        view_index = data.index(view_file)
        assert security_xml_index < view_index
        assert security_csv_index < view_index


def test_loans_manifest_loads_own_view_before_inherited_view(loans_manifest: dict) -> None:
    data = loans_manifest["data"]
    loan_index = data.index("views/library_loan_views.xml")
    book_index = data.index("views/library_book_views.xml")
    assert loan_index < book_index, (
        "the inherited book form references library.loan fields — loading it "
        "before the loan view file itself is fine at runtime, but keeping the "
        "own-model view first documents the ownership boundary clearly"
    )


def test_core_declares_book_views(core_book_views_tree: ET.ElementTree) -> None:
    ids = _record_ids(core_book_views_tree, model="ir.ui.view")
    assert "view_library_book_tree" in ids
    assert "view_library_book_form" in ids
    assert "view_library_book_search" in ids


def test_core_view_records_target_library_book(
    core_book_views_tree: ET.ElementTree,
) -> None:
    for record in _records(core_book_views_tree, model="ir.ui.view"):
        model = _field_text(record, field_name="model")
        assert model == "library.book", (
            f"view {record.get('id')!r} in library_core must target library.book, "
            f"got {model!r}"
        )


def test_core_declares_book_action(core_book_views_tree: ET.ElementTree) -> None:
    ids = _record_ids(core_book_views_tree, model="ir.actions.act_window")
    assert "action_library_book" in ids


def test_core_book_action_targets_library_book(
    core_book_views_tree: ET.ElementTree,
) -> None:
    record = _find_record(core_book_views_tree, record_id="action_library_book")
    assert _field_text(record, field_name="res_model") == "library.book"


def test_core_book_action_view_mode_includes_tree_and_form(
    core_book_views_tree: ET.ElementTree,
) -> None:
    record = _find_record(core_book_views_tree, record_id="action_library_book")
    view_mode = _field_text(record, field_name="view_mode")
    modes = [item.strip() for item in view_mode.split(",")]
    assert "tree" in modes
    assert "form" in modes


def test_core_declares_root_and_book_menu(core_book_views_tree: ET.ElementTree) -> None:
    menus = _menuitem_ids(core_book_views_tree)
    assert "menu_library_root" in menus
    assert "menu_library_catalog" in menus
    assert "menu_library_book" in menus


def test_core_root_menu_is_top_level(core_book_views_tree: ET.ElementTree) -> None:
    root_menu = _find_menuitem(core_book_views_tree, menu_id="menu_library_root")
    assert root_menu.get("parent") in (None, ""), (
        "menu_library_root is the top-level entry; it must have no parent so "
        "downstream addons can hang their sub-menus off it"
    )


def test_core_book_menu_hangs_off_catalog(core_book_views_tree: ET.ElementTree) -> None:
    book_menu = _find_menuitem(core_book_views_tree, menu_id="menu_library_book")
    assert book_menu.get("parent") == "library_core.menu_library_catalog"


def test_core_catalog_menu_hangs_off_root(core_book_views_tree: ET.ElementTree) -> None:
    catalog = _find_menuitem(core_book_views_tree, menu_id="menu_library_catalog")
    assert catalog.get("parent") == CORE_ROOT_MENU


def test_core_book_menu_binds_book_action(core_book_views_tree: ET.ElementTree) -> None:
    book_menu = _find_menuitem(core_book_views_tree, menu_id="menu_library_book")
    assert book_menu.get("action") == "action_library_book", (
        "the Books menuitem must fire action_library_book — otherwise clicking "
        "it opens nothing"
    )


def test_core_root_menu_gated_by_core_user_group(
    core_book_views_tree: ET.ElementTree,
) -> None:
    root_menu = _find_menuitem(core_book_views_tree, menu_id="menu_library_root")
    groups = root_menu.get("groups", "")
    assert CORE_USER_GROUP in groups, (
        f"the Library root menu must be gated by {CORE_USER_GROUP} so users "
        f"without any library role don't see it in the app switcher"
    )


def test_loans_declares_loan_views(loans_loan_views_tree: ET.ElementTree) -> None:
    ids = _record_ids(loans_loan_views_tree, model="ir.ui.view")
    assert "view_library_loan_tree" in ids
    assert "view_library_loan_form" in ids
    assert "view_library_loan_search" in ids


def test_loans_view_records_target_library_loan(
    loans_loan_views_tree: ET.ElementTree,
) -> None:
    for record in _records(loans_loan_views_tree, model="ir.ui.view"):
        model = _field_text(record, field_name="model")
        assert model == "library.loan", (
            f"view {record.get('id')!r} in the loan views file must target "
            f"library.loan, got {model!r}"
        )


def test_loans_declares_loan_action(loans_loan_views_tree: ET.ElementTree) -> None:
    ids = _record_ids(loans_loan_views_tree, model="ir.actions.act_window")
    assert "action_library_loan" in ids


def test_loans_loan_action_targets_library_loan(
    loans_loan_views_tree: ET.ElementTree,
) -> None:
    record = _find_record(loans_loan_views_tree, record_id="action_library_loan")
    assert _field_text(record, field_name="res_model") == "library.loan"


def test_loans_declares_loan_menuitems(loans_loan_views_tree: ET.ElementTree) -> None:
    menus = _menuitem_ids(loans_loan_views_tree)
    assert "menu_library_loans_section" in menus
    assert "menu_library_loan" in menus


def test_loans_does_not_redeclare_root_menu(
    loans_loan_views_tree: ET.ElementTree,
) -> None:
    menus = _menuitem_ids(loans_loan_views_tree)
    assert "menu_library_root" not in menus, (
        "the Library root menu is owned by library_core; redeclaring it in "
        "library_loans would create a duplicate top-level entry"
    )


def test_loans_section_menu_parents_off_core_root(
    loans_loan_views_tree: ET.ElementTree,
) -> None:
    section = _find_menuitem(
        loans_loan_views_tree, menu_id="menu_library_loans_section"
    )
    assert section.get("parent") == CORE_ROOT_MENU, (
        f"the Loans section must attach to {CORE_ROOT_MENU} — the whole point "
        f"of the depends chain is that downstream addons plug into the "
        f"upstream navigation"
    )


def test_loans_leaf_menu_parents_off_own_section(
    loans_loan_views_tree: ET.ElementTree,
) -> None:
    leaf = _find_menuitem(loans_loan_views_tree, menu_id="menu_library_loan")
    assert leaf.get("parent") == LOANS_SECTION_MENU


def test_loans_leaf_menu_binds_loan_action(
    loans_loan_views_tree: ET.ElementTree,
) -> None:
    leaf = _find_menuitem(loans_loan_views_tree, menu_id="menu_library_loan")
    assert leaf.get("action") == "action_library_loan"


def test_loans_section_menu_gated_by_officer_group(
    loans_loan_views_tree: ET.ElementTree,
) -> None:
    section = _find_menuitem(
        loans_loan_views_tree, menu_id="menu_library_loans_section"
    )
    groups = section.get("groups", "")
    assert LOANS_OFFICER_GROUP in groups, (
        f"the Loans section must be gated by {LOANS_OFFICER_GROUP} so a plain "
        f"library user (read-only on books) doesn't see the loan module"
    )


def test_loans_book_views_are_inherited(loans_book_views_tree: ET.ElementTree) -> None:
    for record in _records(loans_book_views_tree, model="ir.ui.view"):
        inherit = _field_ref(record, field_name="inherit_id")
        assert inherit, (
            f"every view in library_loans/views/library_book_views.xml must be an "
            f"inheritance overlay — record {record.get('id')!r} has no inherit_id"
        )


def test_loans_book_form_extends_core_form(loans_book_views_tree: ET.ElementTree) -> None:
    record = _find_record(loans_book_views_tree, record_id="view_library_book_form_loans")
    assert _field_ref(record, field_name="inherit_id") == CORE_BOOK_FORM_VIEW, (
        "the loan overlay must inherit library_core.view_library_book_form so it "
        "extends the shared form rather than replacing it"
    )
    assert _field_text(record, field_name="model") == "library.book"


def test_loans_book_form_overlay_mentions_loan_count(
    loans_book_views_tree: ET.ElementTree,
) -> None:
    record = _find_record(
        loans_book_views_tree, record_id="view_library_book_form_loans"
    )
    arch = _field_element(record, field_name="arch")
    field_names = {node.get("name") for node in arch.iter("field")}
    assert "loan_count" in field_names, (
        "the loan overlay must surface the loan_count field contributed by "
        "library_loans' _inherit on library.book"
    )
    assert "loan_ids" in field_names


def test_loans_book_tree_overlay_inherits_core_tree(
    loans_book_views_tree: ET.ElementTree,
) -> None:
    record = _find_record(
        loans_book_views_tree, record_id="view_library_book_tree_loans"
    )
    assert _field_ref(record, field_name="inherit_id") == CORE_BOOK_TREE_VIEW


def test_view_records_have_arch_field(
    core_book_views_tree: ET.ElementTree,
    loans_loan_views_tree: ET.ElementTree,
    loans_book_views_tree: ET.ElementTree,
) -> None:
    for label, tree in (
        ("core-book", core_book_views_tree),
        ("loans-loan", loans_loan_views_tree),
        ("loans-book", loans_book_views_tree),
    ):
        for record in _records(tree, model="ir.ui.view"):
            arch = _field_element(record, field_name="arch")
            assert arch is not None, (
                f"{label}: view {record.get('id')!r} must have an <arch> field — "
                f"Odoo will crash on install without one"
            )


def test_all_xmlids_are_unique_per_file(
    core_book_views_tree: ET.ElementTree,
    loans_loan_views_tree: ET.ElementTree,
    loans_book_views_tree: ET.ElementTree,
) -> None:
    for label, tree in (
        ("core-book", core_book_views_tree),
        ("loans-loan", loans_loan_views_tree),
        ("loans-book", loans_book_views_tree),
    ):
        ids = _all_xmlids(tree)
        assert len(ids) == len(set(ids)), (
            f"{label}: duplicate xml-id in views file — {ids}"
        )


def _records(tree: ET.ElementTree, *, model: str) -> list[ET.Element]:
    return [rec for rec in tree.getroot().iter("record") if rec.get("model") == model]


def _record_ids(tree: ET.ElementTree, *, model: str) -> set[str]:
    return {rec.get("id", "") for rec in _records(tree, model=model)}


def _find_record(tree: ET.ElementTree, *, record_id: str) -> ET.Element:
    for record in tree.getroot().iter("record"):
        if record.get("id") == record_id:
            return record
    raise AssertionError(f"no <record id={record_id!r}> in views file")


def _menuitem_ids(tree: ET.ElementTree) -> set[str]:
    return {menu.get("id", "") for menu in tree.getroot().iter("menuitem")}


def _find_menuitem(tree: ET.ElementTree, *, menu_id: str) -> ET.Element:
    for menu in tree.getroot().iter("menuitem"):
        if menu.get("id") == menu_id:
            return menu
    raise AssertionError(f"no <menuitem id={menu_id!r}> in views file")


def _field_text(record: ET.Element, *, field_name: str) -> str:
    for field in record.findall("field"):
        if field.get("name") == field_name:
            return field.text or ""
    return ""


def _field_ref(record: ET.Element, *, field_name: str) -> str:
    for field in record.findall("field"):
        if field.get("name") == field_name:
            return field.get("ref", "")
    return ""


def _field_element(record: ET.Element, *, field_name: str) -> ET.Element | None:
    for field in record.findall("field"):
        if field.get("name") == field_name:
            return field
    return None


def _all_xmlids(tree: ET.ElementTree) -> list[str]:
    ids: list[str] = []
    for record in tree.getroot().iter("record"):
        ids.append(record.get("id", ""))
    for menu in tree.getroot().iter("menuitem"):
        ids.append(menu.get("id", ""))
    return ids
