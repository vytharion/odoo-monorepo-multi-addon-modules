#!/usr/bin/env bash
# Run the addon test suites end-to-end inside the odoo container.
#
# Uses a throwaway database (${ODOO_TEST_DB}) so the developer's working
# database is never mutated. --test-enable installs the addons and runs
# every @tagged unit-test they ship; --stop-after-init exits on success
# or bubbles up the failure so this script can be dropped into CI as-is.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST_DB="${ODOO_TEST_DB:-library_test}"
ADDONS_CSV="$(python3 "${REPO_ROOT}/scripts/manifest_graph.py" --format csv)"

echo "running odoo test suites for: ${ADDONS_CSV} on database: ${TEST_DB}"

docker compose exec -T odoo \
    odoo -c /etc/odoo/odoo.conf \
        -d "${TEST_DB}" \
        -i "${ADDONS_CSV}" \
        --test-enable \
        --log-level=test \
        --stop-after-init
