# odoo-monorepo-multi-addon-modules

Companion repository for the article at <https://odoo.nicedx.com/odoo-monorepo-multi-addon-modules/>.

Walk the lessons by stepping through git commits — each major step has its own commit.

## Layout

```
.
├── addons/          # first-party addon modules (mounted at /mnt/custom-addons)
├── vendor/          # third-party addons (mounted at /mnt/vendor-addons)
├── config/
│   └── odoo.conf    # addons_path wires both mounts into the runtime
├── docker-compose.yml  # Odoo 19 + PostgreSQL 16
├── .env.example     # copy to .env before `docker compose up`
├── pyproject.toml   # pytest config for static validation
└── tests/           # asserts the runtime shape stays consistent
```

## Quick start

```bash
cp .env.example .env
docker compose up -d
open http://localhost:8069
```

## Running the validation suite

```bash
uv sync --group dev
uv run pytest
```
