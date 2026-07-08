"""Static validation of the install / upgrade / test tooling.

Step 7 adds the developer-facing entry points that install, upgrade,
and test the multi-addon stack against a real Odoo container:

* ``scripts/manifest_graph.py`` walks ``addons/*/__manifest__.py`` with
  :mod:`ast` and returns the topological install order derived from
  each addon's ``depends`` list. This is the *canonical* order that
  ``odoo-bin -i`` / ``-u`` should receive — never a hand-typed list.
* ``scripts/install_stack.sh`` runs ``odoo -i <csv> --stop-after-init``
  against a fresh database.
* ``scripts/upgrade_stack.sh`` runs ``odoo -u <csv> --stop-after-init``
  against an existing database (schema-changing upgrade cycle).
* ``scripts/run_odoo_tests.sh`` runs ``odoo -i <csv> --test-enable``
  against a throwaway database so the working DB is never mutated.
* ``Makefile`` gives operators one entry point per action (``up``,
  ``install``, ``upgrade``, ``odoo-tests``, ``pytest``, ``order``).

We never boot Odoo from pytest — Odoo itself is only importable inside
its own runtime. Everything below is a hermetic parse of files on disk,
same discipline as steps 1-6.
"""
from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import manifest_graph  # noqa: E402


CORE_ADDON = "library_core"
LOANS_ADDON = "library_loans"


@pytest.fixture(scope="session")
def scripts_dir(repo_root: Path) -> Path:
    return repo_root / "scripts"


@pytest.fixture(scope="session")
def install_script(scripts_dir: Path) -> Path:
    return scripts_dir / "install_stack.sh"


@pytest.fixture(scope="session")
def upgrade_script(scripts_dir: Path) -> Path:
    return scripts_dir / "upgrade_stack.sh"


@pytest.fixture(scope="session")
def odoo_tests_script(scripts_dir: Path) -> Path:
    return scripts_dir / "run_odoo_tests.sh"


@pytest.fixture(scope="session")
def makefile_text(repo_root: Path) -> str:
    return (repo_root / "Makefile").read_text()


def test_scripts_directory_exists(scripts_dir: Path) -> None:
    assert scripts_dir.is_dir(), (
        "step 7 introduces scripts/ as the single home for the install / "
        "upgrade / test wrappers — Makefile targets delegate here"
    )


def test_manifest_graph_module_exists(scripts_dir: Path) -> None:
    assert (scripts_dir / "manifest_graph.py").is_file()


def test_all_wrapper_scripts_present(
    install_script: Path,
    upgrade_script: Path,
    odoo_tests_script: Path,
) -> None:
    for script in (install_script, upgrade_script, odoo_tests_script):
        assert script.is_file(), f"missing wrapper script: {script.name}"


@pytest.mark.parametrize(
    "script_name",
    ["install_stack.sh", "upgrade_stack.sh", "run_odoo_tests.sh"],
)
def test_wrapper_scripts_are_executable(scripts_dir: Path, script_name: str) -> None:
    script = scripts_dir / script_name
    mode = script.stat().st_mode
    assert mode & stat.S_IXUSR, (
        f"{script_name} must be chmod +x — the Makefile calls ./scripts/{script_name} "
        f"directly, not via an explicit `bash` prefix"
    )


@pytest.mark.parametrize(
    "script_name",
    ["install_stack.sh", "upgrade_stack.sh", "run_odoo_tests.sh"],
)
def test_wrapper_scripts_use_strict_mode(scripts_dir: Path, script_name: str) -> None:
    text = (scripts_dir / script_name).read_text()
    assert "set -euo pipefail" in text, (
        f"{script_name} must run under `set -euo pipefail` so a failed docker "
        f"exec propagates the non-zero exit code up to make / CI"
    )


def test_install_script_uses_dash_i_and_stop_after_init(install_script: Path) -> None:
    text = install_script.read_text()
    assert " -i " in text or '-i "${ADDONS_CSV}"' in text
    assert "--stop-after-init" in text, (
        "install_stack.sh must pass --stop-after-init so the container exits "
        "as soon as the modules finish installing"
    )


def test_upgrade_script_uses_dash_u(upgrade_script: Path) -> None:
    text = upgrade_script.read_text()
    assert " -u " in text or '-u "${ADDONS_CSV}"' in text, (
        "upgrade_stack.sh must call odoo with -u so existing data is preserved "
        "while models / views / data are re-applied"
    )
    assert "--stop-after-init" in text


def test_odoo_tests_script_enables_test_mode(odoo_tests_script: Path) -> None:
    text = odoo_tests_script.read_text()
    assert "--test-enable" in text, (
        "run_odoo_tests.sh must pass --test-enable so @tagged unit tests run "
        "after the addons install"
    )
    assert "--stop-after-init" in text


def test_odoo_tests_script_uses_throwaway_db(odoo_tests_script: Path) -> None:
    text = odoo_tests_script.read_text()
    assert "ODOO_TEST_DB" in text, (
        "run_odoo_tests.sh must route to a dedicated test database — reusing "
        "the working DB would leak partially-installed addons on failure"
    )


@pytest.mark.parametrize(
    "script_name",
    ["install_stack.sh", "upgrade_stack.sh", "run_odoo_tests.sh"],
)
def test_scripts_compute_addons_from_manifest_graph(
    scripts_dir: Path, script_name: str
) -> None:
    text = (scripts_dir / script_name).read_text()
    assert "scripts/manifest_graph.py" in text, (
        f"{script_name} must derive the addon list from manifest_graph.py so "
        f"adding a new addon updates every wrapper simultaneously"
    )


def test_install_and_test_scripts_go_through_docker_compose(
    install_script: Path, odoo_tests_script: Path
) -> None:
    for script in (install_script, odoo_tests_script):
        text = script.read_text()
        assert "docker compose exec" in text, (
            f"{script.name} must call the odoo binary inside the running "
            f"container — otherwise the developer needs an Odoo installed on "
            f"the host, defeating the point of docker-compose"
        )


def test_makefile_exists(repo_root: Path) -> None:
    assert (repo_root / "Makefile").is_file()


@pytest.mark.parametrize(
    "target",
    ["help", "up", "down", "logs", "install", "upgrade", "odoo-tests", "pytest", "order"],
)
def test_makefile_declares_expected_targets(makefile_text: str, target: str) -> None:
    marker = f"{target}:"
    assert marker in makefile_text, f"Makefile is missing target: {target}"


def test_makefile_default_goal_is_help(makefile_text: str) -> None:
    assert ".DEFAULT_GOAL := help" in makefile_text, (
        "`make` with no arguments should print the target list, not silently "
        "start containers"
    )


def test_makefile_install_delegates_to_shell_script(makefile_text: str) -> None:
    assert "./scripts/install_stack.sh" in makefile_text
    assert "./scripts/upgrade_stack.sh" in makefile_text
    assert "./scripts/run_odoo_tests.sh" in makefile_text


def test_manifest_graph_discovers_local_addons(repo_root: Path) -> None:
    names = manifest_graph.discover_addons(repo_root / "addons")
    assert CORE_ADDON in names
    assert LOANS_ADDON in names


def test_manifest_graph_ignores_gitkeep_and_nonaddon_dirs(repo_root: Path) -> None:
    names = manifest_graph.discover_addons(repo_root / "addons")
    assert ".gitkeep" not in names, (
        "discover_addons must skip the .gitkeep sentinel — it isn't a directory"
    )


def test_install_order_places_dependency_before_dependent(repo_root: Path) -> None:
    order = manifest_graph.install_order(repo_root / "addons")
    assert order.index(CORE_ADDON) < order.index(LOANS_ADDON), (
        f"{LOANS_ADDON} depends on {CORE_ADDON} in its manifest — the "
        f"topological sort must return core first or `odoo-bin -i` will "
        f"fail with 'Reference not found: library_core.menu_library_root'"
    )


def test_install_argument_matches_topological_order(repo_root: Path) -> None:
    order = manifest_graph.install_order(repo_root / "addons")
    argument = manifest_graph.install_argument(repo_root / "addons")
    assert argument == ",".join(order)


def test_install_argument_is_odoo_bin_ready(repo_root: Path) -> None:
    argument = manifest_graph.install_argument(repo_root / "addons")
    assert " " not in argument, (
        "odoo-bin -i expects a comma-separated list without spaces; a stray "
        "space silently truncates the list"
    )
    assert argument.startswith(f"{CORE_ADDON},")


def test_manifest_graph_depends_of_returns_only_declared_deps(repo_root: Path) -> None:
    core_deps = manifest_graph.depends_of(CORE_ADDON, repo_root / "addons")
    loans_deps = manifest_graph.depends_of(LOANS_ADDON, repo_root / "addons")
    assert "base" in core_deps
    assert CORE_ADDON in loans_deps
    assert "base" in loans_deps


def test_manifest_graph_cli_prints_csv(repo_root: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "manifest_graph.py"), "--format", "csv"],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    stdout = result.stdout.strip()
    assert stdout == manifest_graph.install_argument(repo_root / "addons")


def test_manifest_graph_cli_lines_format_emits_one_per_row(repo_root: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "manifest_graph.py"), "--format", "lines"],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    expected = manifest_graph.install_order(repo_root / "addons")
    assert lines == expected


def test_manifest_graph_raises_on_missing_addon(repo_root: Path) -> None:
    with pytest.raises(manifest_graph.ManifestError):
        manifest_graph.load_manifest("does_not_exist", repo_root / "addons")


def test_manifest_graph_detects_cycle(tmp_path: Path) -> None:
    _write_stub_addon(tmp_path, "alpha", depends=["beta"])
    _write_stub_addon(tmp_path, "beta", depends=["alpha"])
    with pytest.raises(manifest_graph.ManifestError, match="cycle"):
        manifest_graph.install_order(tmp_path)


def test_manifest_graph_sort_is_stable_for_independent_addons(tmp_path: Path) -> None:
    _write_stub_addon(tmp_path, "zebra", depends=["base"])
    _write_stub_addon(tmp_path, "alpha", depends=["base"])
    _write_stub_addon(tmp_path, "middle", depends=["base"])
    order = manifest_graph.install_order(tmp_path)
    assert order == ["alpha", "middle", "zebra"], (
        "when two addons have no dependency relation the order must be "
        "alphabetical so the -i argument is deterministic across machines"
    )


def _write_stub_addon(base: Path, name: str, *, depends: list[str]) -> None:
    addon_dir = base / name
    addon_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"name": name, "depends": depends, "data": []}
    (addon_dir / "__manifest__.py").write_text(repr(manifest))
