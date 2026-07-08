"""Compute the manifest-depends install order for the monorepo.

Odoo installs addons in topological order: an addon is installed only
after every module it names in ``depends`` is already installed. Odoo
resolves this internally, but for local tooling (Makefile targets,
CI jobs, the wrapper scripts under ``scripts/``) we want the same order
computed *outside* the container so ``-i`` / ``-u`` invocations are
deterministic and readable.

This module walks ``addons/*/__manifest__.py`` with :mod:`ast`, extracts
the ``depends`` list of every first-party addon, and returns a stable
topological order. It never imports the addons themselves — Odoo isn't
importable outside its runtime, so an AST parse is the only hermetic
option.

The CLI (``python -m scripts.manifest_graph``) prints the order as a
comma-separated list, ready to hand straight to ``odoo-bin -i``.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
ADDONS_DIR = REPO_ROOT / "addons"


class ManifestError(RuntimeError):
    """Raised when a manifest file is malformed or unreadable."""


def discover_addons(addons_dir: Path = ADDONS_DIR) -> list[str]:
    """Return the sorted list of first-party addon technical names."""
    if not addons_dir.is_dir():
        raise ManifestError(f"addons directory missing: {addons_dir}")
    names: list[str] = []
    for child in sorted(addons_dir.iterdir()):
        if _looks_like_addon(child):
            names.append(child.name)
    return names


def _looks_like_addon(path: Path) -> bool:
    if not path.is_dir():
        return False
    return (path / "__manifest__.py").is_file()


def load_manifest(addon_name: str, addons_dir: Path = ADDONS_DIR) -> dict:
    """Return the parsed manifest dict for ``addon_name``."""
    manifest_path = addons_dir / addon_name / "__manifest__.py"
    if not manifest_path.is_file():
        raise ManifestError(f"no manifest for addon: {addon_name}")
    raw = manifest_path.read_text()
    try:
        return ast.literal_eval(raw)
    except (ValueError, SyntaxError) as exc:
        raise ManifestError(f"malformed manifest for {addon_name}: {exc}") from exc


def depends_of(addon_name: str, addons_dir: Path = ADDONS_DIR) -> list[str]:
    """Return the ``depends`` list for ``addon_name``."""
    manifest = load_manifest(addon_name, addons_dir=addons_dir)
    raw = manifest.get("depends", [])
    if not isinstance(raw, list):
        raise ManifestError(f"{addon_name}: depends must be a list, got {type(raw)!r}")
    return [str(item) for item in raw]


def install_order(addons_dir: Path = ADDONS_DIR) -> list[str]:
    """Return first-party addons in a stable topological install order.

    Third-party / stdlib modules named in ``depends`` (e.g. ``base``,
    ``mail``) are ignored — Odoo already ships them, they never enter
    the tutorial's install command.
    """
    local_addons = discover_addons(addons_dir=addons_dir)
    local_set = set(local_addons)
    graph = {name: [d for d in depends_of(name, addons_dir=addons_dir) if d in local_set]
             for name in local_addons}
    return _kahn_sort(local_addons, graph)


def _kahn_sort(nodes: list[str], graph: dict[str, list[str]]) -> list[str]:
    remaining = {node: list(graph[node]) for node in nodes}
    ordered: list[str] = []
    while remaining:
        ready = sorted(name for name, deps in remaining.items() if not deps)
        if not ready:
            raise ManifestError(f"cycle detected among addons: {sorted(remaining)}")
        for name in ready:
            ordered.append(name)
            del remaining[name]
        for deps in remaining.values():
            deps[:] = [d for d in deps if d in remaining]
    return ordered


def install_argument(addons_dir: Path = ADDONS_DIR) -> str:
    """Return the comma-separated addon list for ``odoo-bin -i``."""
    return ",".join(install_order(addons_dir=addons_dir))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="manifest_graph",
        description="Print the manifest-depends install order for first-party addons.",
    )
    parser.add_argument(
        "--format",
        choices=("csv", "lines"),
        default="csv",
        help="csv (default) prints odoo-bin ready 'a,b,c'; lines prints one per row",
    )
    args = parser.parse_args(argv)
    ordered = install_order()
    if args.format == "csv":
        print(install_argument())
    else:
        for name in ordered:
            print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
