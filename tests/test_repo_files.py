"""WP-01 acceptance tests: repository skeleton (justfile, CI workflow, LICENSE, spec.lock, README)."""

import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

STANDARD_RECIPES = [
    "bootstrap",
    "test",
    "test-all",
    "golden",
    "e2e",
    "mutants",
    "lint",
    "ci",
    "sync-spec",
]

# SHA-256 of the Apache-2.0 text as committed in every pdk repository: the
# apache.org LICENSE-2.0.txt with its leading blank line dropped and one extra
# blank line at the end (the same text as pdk-spec's LICENSE).
APACHE_2_SHA256 = "c95bae1d1ce0235ecccd3560b772ec1efb97f348a79f0fbe0a634f0c2ccefe2c"


def just(*args):
    return subprocess.run(
        ["just", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )


def dump_recipes():
    result = just("--dump", "--dump-format", "json")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["recipes"]


def body_text(recipe):
    """The recipe body as plain lines of text (interpolations are not used here)."""
    return ["".join(part if isinstance(part, str) else "" for part in line) for line in recipe["body"]]


def dependencies(recipe):
    return [dep["recipe"] for dep in recipe["dependencies"]]


EXACT_VERSION = re.compile(r"^\d+\.\d+\.\d+$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")


def load_workflow():
    return yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())


class JustfileTests(unittest.TestCase):
    def test_justfile_has_standard_recipes(self):
        result = just("--summary")
        self.assertEqual(result.returncode, 0, result.stderr)
        recipes = result.stdout.split()
        for recipe in STANDARD_RECIPES:
            self.assertIn(recipe, recipes)

    def test_ci_does_not_depend_on_bootstrap(self):
        result = just("--dump", "--dump-format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        recipes = json.loads(result.stdout)["recipes"]
        seen, stack = set(), ["ci"]
        while stack:
            name = stack.pop()
            if name in seen:
                continue
            seen.add(name)
            self.assertNotEqual(name, "bootstrap", "ci must not depend on bootstrap")
            recipe = recipes[name]
            body = json.dumps(recipe["body"])
            self.assertNotIn("bootstrap", body, f"recipe {name} invokes bootstrap")
            stack.extend(dep["recipe"] for dep in recipe["dependencies"])

    def test_ci_runs_exactly_lint_then_test_all(self):
        ci = dump_recipes()["ci"]
        self.assertEqual(dependencies(ci), ["lint", "test-all"])
        self.assertEqual(ci["body"], [])

    def test_test_all_runs_test(self):
        recipes = dump_recipes()
        self.assertEqual(dependencies(recipes["test-all"]), ["test"])
        self.assertEqual(recipes["test-all"]["body"], [])

    def test_test_recipe_runs_both_suites(self):
        lines = body_text(dump_recipes()["test"])
        self.assertTrue(
            any(re.search(r"python3 -m unittest discover -s tests -p 'test_\*\.py'", l) for l in lines),
            lines,
        )
        self.assertIn("sh tests/sync_spec_test.sh", lines)

    def test_bootstrap_installs_requirements_dev(self):
        lines = body_text(dump_recipes()["bootstrap"])
        self.assertIn("python3 -m pip install -r requirements-dev.txt", lines)

    def test_placeholder_recipes_exit_zero_with_message(self):
        for recipe in ["golden", "e2e", "mutants"]:
            with self.subTest(recipe=recipe):
                result = just(recipe)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("nothing to do yet", result.stdout)


class CiWorkflowTests(unittest.TestCase):
    def test_ci_workflow_shape(self):
        workflow = load_workflow()
        # PyYAML reads the bare key `on` as boolean True.
        triggers = workflow.get("on", workflow.get(True))
        self.assertIn("pull_request", triggers)
        self.assertEqual(triggers["push"]["branches"], ["main"])
        self.assertEqual(list(workflow["jobs"]), ["ci"])
        runs = [step.get("run") for step in workflow["jobs"]["ci"]["steps"]]
        self.assertEqual(runs[-1], "just ci")
        self.assertIn("just bootstrap", runs)
        self.assertLess(runs.index("just bootstrap"), len(runs) - 1)

    def test_tool_versions_are_exact(self):
        steps = load_workflow()["jobs"]["ci"]["steps"]

        def with_of(action):
            matches = [s for s in steps if str(s.get("uses", "")).startswith(action + "@")]
            self.assertEqual(len(matches), 1, f"expected one {action} step")
            return matches[0].get("with", {})

        self.assertRegex(str(with_of("extractions/setup-just").get("just-version", "")), EXACT_VERSION)
        self.assertRegex(str(with_of("actions/setup-python").get("python-version", "")), EXACT_VERSION)

    def test_workflow_permissions_and_checkout_credentials(self):
        workflow = load_workflow()
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertNotIn("permissions", workflow["jobs"]["ci"])
        checkout = [
            s for s in workflow["jobs"]["ci"]["steps"] if str(s.get("uses", "")).startswith("actions/checkout@")
        ]
        self.assertEqual(len(checkout), 1)
        self.assertIs(checkout[0].get("with", {}).get("persist-credentials"), False)

    def test_actions_pinned_to_sha(self):
        text = (ROOT / ".github/workflows/ci.yml").read_text()
        uses = [line for line in text.splitlines() if re.match(r"\s*-?\s*uses:", line)]
        self.assertTrue(uses, "workflow uses no actions")
        pinned = re.compile(r"\s*-?\s*uses:\s*[\w.-]+/[\w./-]+@[0-9a-f]{40}\s+#\s*v\d+(\.\d+)*\s*$")
        for line in uses:
            with self.subTest(line=line):
                self.assertRegex(line, pinned)


class RepoFileTests(unittest.TestCase):
    def test_license_is_apache_2(self):
        data = (ROOT / "LICENSE").read_bytes()
        self.assertIn(b"Apache License", data[:200])
        self.assertIn(b"Version 2.0, January 2004", data[:200])
        self.assertEqual(hashlib.sha256(data).hexdigest(), APACHE_2_SHA256)

    def test_spec_lock_committed_unpinned(self):
        lock = json.loads((ROOT / "spec.lock").read_text())
        self.assertEqual(lock, {"version": None, "sha256": None})

    def test_spec_lock_format(self):
        # Holds unpinned and pinned (ADR 015): both null, or semver plus lowercase hex.
        lock = json.loads((ROOT / "spec.lock").read_text())
        self.assertEqual(sorted(lock), ["sha256", "version"])
        if lock["version"] is None or lock["sha256"] is None:
            self.assertEqual(lock, {"version": None, "sha256": None}, "half-pinned spec.lock")
        else:
            self.assertRegex(lock["version"], SEMVER)
            self.assertRegex(lock["sha256"], r"^[0-9a-f]{64}$")

    def test_requirements_dev_pins_pyyaml_exactly(self):
        lines = [
            line.strip()
            for line in (ROOT / "requirements-dev.txt").read_text().splitlines()
            if line.strip() and not line.startswith("#")
        ]
        self.assertEqual(lines, ["PyYAML==6.0.3"])

    def test_readme_documents_pack_layout(self):
        readme = (ROOT / "README.md").read_text()
        for item in ["pack.json", "policies/*.cedar", "tests/*.yaml"]:
            self.assertIn(item, readme)
        self.assertFalse((ROOT / "packs").exists(), "no packs before WP18")

    def test_readme_states_supported_spec_versions_and_current_status(self):
        readme = (ROOT / "README.md").read_text()
        self.assertRegex(readme, r"(?m)^## Supported `pdk-spec` versions$")
        self.assertNotIn("Status: not started", readme)


if __name__ == "__main__":
    unittest.main()
