# pdk-policy-packs task runner. `just ci` runs exactly what CI runs, in the same order.
# CI installs tools with `just bootstrap` first; `ci` itself never depends on it.

set shell := ["sh", "-eu", "-c"]

# List the recipes.
default:
    @just --list

# Install toolchains and pinned validators.
bootstrap:
    python3 -m pip install -r requirements-dev.txt

# Run every test (the suite is small, so there is no affected-only filter yet).
test:
    python3 -m unittest discover -s tests -p 'test_*.py' -v
    sh tests/sync_spec_test.sh

# Run everything, ignoring the affected-only filter.
test-all: test

# Re-record snapshots. Never run in CI.
golden:
    @echo "golden: no snapshots in pdk-policy-packs yet; nothing to do yet"

# Parity suite and act-based smoke tests.
e2e:
    @echo "e2e: no end-to-end suite in pdk-policy-packs yet; nothing to do yet"

# Mutation testing.
mutants:
    @echo "mutants: no mutation targets in pdk-policy-packs yet; nothing to do yet"

# Lint gates: JSON and YAML well-formedness. Cedar validation arrives with `pdk policy validate` (WP18).
lint:
    python3 scripts/check_wellformed.py

# Exactly what CI runs, in the same order.
ci: lint test-all

# Vendor the pdk-spec release pinned in spec.lock into vendor/spec/.
sync-spec:
    sh scripts/sync-spec.sh
