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

# SHA-256 of the Apache-2.0 text as committed in every pdk repository
# (the apache.org LICENSE-2.0.txt without its leading blank line).
APACHE_2_SHA256 = "c95bae1d1ce0235ecccd3560b772ec1efb97f348a79f0fbe0a634f0c2ccefe2c"


def just(*args):
    return subprocess.run(
        ["just", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )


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


if __name__ == "__main__":
    unittest.main()
