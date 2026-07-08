#!/usr/bin/env bash
# Upgrade one or more addons in-place against an existing database.
#
# By default upgrades every first-party addon (topologically ordered).
# Pass an addon name (or comma-separated list) as the first argument to
# scope the upgrade — this is what you want after touching a specific
# module's models/data/views.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_NAME="${ODOO_DB:-library}"

if [ "$#" -ge 1 ] && [ -n "$1" ]; then
    ADDONS_CSV="$1"
else
    ADDONS_CSV="$(python3 "${REPO_ROOT}/scripts/manifest_graph.py" --format csv)"
fi

echo "upgrading addons: ${ADDONS_CSV} in database: ${DB_NAME}"

docker compose exec -T odoo \
    odoo -c /etc/odoo/odoo.conf \
        -d "${DB_NAME}" \
        -u "${ADDONS_CSV}" \
        --stop-after-init
