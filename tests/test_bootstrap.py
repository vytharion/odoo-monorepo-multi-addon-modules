"""Static validation of the monorepo bootstrap step.

The runtime itself lives in Docker; these tests only assert that the
configuration files declare the shape we promise in the article:
Odoo 19 image, PostgreSQL 16 image, addons + vendor mounts wired to the
addons_path in odoo.conf.
"""
from configparser import ConfigParser
from pathlib import Path

import pytest
import yaml


REQUIRED_TOP_LEVEL_DIRS = ("addons", "vendor", "config", "tests")


@pytest.fixture(scope="session")
def compose_config(repo_root: Path) -> dict:
    compose_path = repo_root / "docker-compose.yml"
    return yaml.safe_load(compose_path.read_text())


@pytest.fixture(scope="session")
def odoo_conf(repo_root: Path) -> ConfigParser:
    parser = ConfigParser()
    parser.read(repo_root / "config" / "odoo.conf")
    return parser


def test_top_level_layout_exists(repo_root: Path) -> None:
    for name in REQUIRED_TOP_LEVEL_DIRS:
        target = repo_root / name
        assert target.is_dir(), f"missing top-level directory: {name}"


def test_env_example_documents_required_vars(repo_root: Path) -> None:
    env_example = (repo_root / ".env.example").read_text()
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "ODOO_PORT"):
        assert key in env_example, f"{key} missing from .env.example"


def test_compose_pins_odoo_19_image(compose_config: dict) -> None:
    odoo_service = compose_config["services"]["odoo"]
    assert odoo_service["image"] == "odoo:19.0"


def test_compose_pins_postgres_16_image(compose_config: dict) -> None:
    db_service = compose_config["services"]["db"]
    assert db_service["image"] == "postgres:16"


def test_odoo_depends_on_healthy_db(compose_config: dict) -> None:
    odoo_service = compose_config["services"]["odoo"]
    depends = odoo_service["depends_on"]
    assert depends["db"]["condition"] == "service_healthy"


def test_compose_mounts_addons_and_vendor_and_config(compose_config: dict) -> None:
    volumes = compose_config["services"]["odoo"]["volumes"]
    joined = "\n".join(volumes)
    assert "./addons:/mnt/custom-addons" in joined
    assert "./vendor:/mnt/vendor-addons" in joined
    assert "./config/odoo.conf:/etc/odoo/odoo.conf" in joined


def test_odoo_conf_addons_path_matches_mounts(odoo_conf: ConfigParser) -> None:
    addons_path = odoo_conf.get("options", "addons_path")
    entries = [item.strip() for item in addons_path.split(",")]
    assert "/mnt/custom-addons" in entries
    assert "/mnt/vendor-addons" in entries


def test_odoo_conf_http_port_matches_default(odoo_conf: ConfigParser) -> None:
    assert odoo_conf.getint("options", "http_port") == 8069


def test_addons_and_vendor_dirs_have_gitkeep(repo_root: Path) -> None:
    for name in ("addons", "vendor"):
        assert (repo_root / name / ".gitkeep").exists(), (
            f"{name}/.gitkeep is required so the empty dir survives git"
        )
