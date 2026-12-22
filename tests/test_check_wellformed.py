"""WP-01 acceptance tests for the JSON and YAML well-formedness lint gate."""

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT / "scripts" / "check_wellformed.py"
FIXTURES = ROOT / "tests" / "fixtures" / "lint"

# scripts/sync-spec.sh must stay byte-identical to pdk-cli's canonical copy
# (pdk-spec ADR 015). Change it in pdk-cli first, then copy it here.
CANONICAL_SYNC_SPEC_SHA256 = "543e3b10a824f1618eeae312eeefc437f7be6c48b18e0202c5ba6dfa32c151d1"


def run_checker(*paths, env=None):
    return subprocess.run(
        [sys.executable, str(CHECKER), *map(str, paths)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
    )


class WellformedLintTests(unittest.TestCase):
    def test_lint_passes_on_repo(self):
        result = run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_lint_rejects_malformed_json(self):
        result = run_checker(FIXTURES / "malformed.json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("tests/fixtures/lint/malformed.json:3:", result.stdout)

    def test_lint_rejects_malformed_yaml(self):
        result = run_checker(FIXTURES / "malformed.yaml")
        self.assertEqual(result.returncode, 1)
        self.assertIn("tests/fixtures/lint/malformed.yaml:3:", result.stdout)

    def test_lint_missing_pyyaml_names_bootstrap(self):
        with tempfile.TemporaryDirectory() as shadow:
            Path(shadow, "yaml.py").write_text('raise ImportError("PyYAML hidden by test")\n')
            env = dict(os.environ, PYTHONPATH=shadow)
            result = run_checker(env=env)
        self.assertEqual(result.returncode, 2)
        self.assertIn("PyYAML", result.stderr)
        self.assertIn("just bootstrap", result.stderr)


class SyncSpecCopyTests(unittest.TestCase):
    def test_sync_spec_is_canonical_copy(self):
        data = (ROOT / "scripts" / "sync-spec.sh").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), CANONICAL_SYNC_SPEC_SHA256)


if __name__ == "__main__":
    unittest.main()
