#!/usr/bin/env bash
# Install the multi-addon stack into a fresh database.
#
# Runs odoo-bin -i <topologically-ordered addon list> inside the running
# odoo container, stops after init, and exits non-zero on failure so the
# developer or CI job can react.
#
# The addon list is computed by scripts/manifest_graph.py so the order
# always matches the current manifests — never hand-edit the list.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_NAME="${ODOO_DB:-library}"
ADDONS_CSV="$(python3 "${REPO_ROOT}/scripts/manifest_graph.py" --format csv)"

echo "installing addons: ${ADDONS_CSV} into database: ${DB_NAME}"

docker compose exec -T odoo \
    odoo -c /etc/odoo/odoo.conf \
        -d "${DB_NAME}" \
        -i "${ADDONS_CSV}" \
        --without-demo=False \
        --stop-after-init
