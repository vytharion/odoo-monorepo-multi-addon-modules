# Convenience wrapper around the shell scripts in scripts/.
# Every target here is thin — the real logic sits in scripts/*.sh so it
# can be reused from CI without depending on GNU make.

SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help up down logs install upgrade odoo-tests pytest order

help: ## show available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

up: ## start db + odoo containers
	docker compose up -d

down: ## stop containers (data volumes preserved)
	docker compose down

logs: ## tail odoo logs
	docker compose logs -f odoo

install: ## install every first-party addon into $$ODOO_DB (fresh db)
	./scripts/install_stack.sh

upgrade: ## upgrade every first-party addon in $$ODOO_DB (schema/data changes)
	./scripts/upgrade_stack.sh

odoo-tests: ## run addon test suites with --test-enable on $$ODOO_TEST_DB
	./scripts/run_odoo_tests.sh

pytest: ## run the hermetic static validation suite
	uv run pytest

order: ## print the topological install order used by the scripts
	python3 scripts/manifest_graph.py --format lines
