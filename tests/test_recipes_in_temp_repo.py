"""WP-01 tests that run the lint gate and the `just lint` / `just sync-spec` recipes
in a throwaway git repository built from this one, so the real tree (and its
vendor/spec/) is never touched and nothing reaches the network.
"""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MALFORMED_JSON = '{"broken": [1, 2,]}\n'
MALFORMED_YAML = "name: broken\nrules: [one, two\nseverity: error\n"


class TempRepo:
    """A git repository holding copies of the justfile and scripts/."""

    def __init__(self, test):
        self.path = Path(tempfile.mkdtemp(prefix="pdk-policy-packs-temp-repo."))
        test.addCleanup(shutil.rmtree, self.path)
        shutil.copy(ROOT / "justfile", self.path / "justfile")
        shutil.copytree(ROOT / "scripts", self.path / "scripts")
        self.git("init", "-q")
        bindir = self.path.parent / (self.path.name + ".bin")
        bindir.mkdir()
        test.addCleanup(shutil.rmtree, bindir)
        stub = bindir / "curl"
        stub.write_text('#!/bin/sh\nfor arg in "$@"; do printf \'%s\\n\' "$arg"; done >> "$CURL_LOG"\nexit 97\n')
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.curl_log = bindir / "curl.log"
        self.env = dict(os.environ)
        self.env.pop("PDK_SPEC_TARBALL", None)
        self.env["PATH"] = f"{bindir}{os.pathsep}{self.env['PATH']}"
        self.env["CURL_LOG"] = str(self.curl_log)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.path, check=True, capture_output=True)

    def write(self, rel, text, track=True):
        path = self.path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if track:
            self.git("add", rel)

    def run(self, *cmd, env=None):
        return subprocess.run(
            list(cmd), cwd=self.path, capture_output=True, text=True, env=env or self.env
        )


def snapshot(path):
    if not path.exists():
        return None
    return sorted(
        (str(p.relative_to(path)), p.read_bytes() if p.is_file() else None) for p in path.rglob("*")
    )


class LintDiscoveryTests(unittest.TestCase):
    def plant(self):
        repo = TempRepo(self)
        repo.write("spec.lock", '{"version": null, "sha256": \n')
        repo.write(".github/workflows/bad.yml", MALFORMED_YAML)
        repo.write("packs/example/tests/bad.yaml", MALFORMED_YAML)
        repo.write("tests/fixtures/other/bad.json", MALFORMED_JSON)
        repo.write("untracked.json", MALFORMED_JSON, track=False)
        # Not reported: the lint fixtures directory and gitignored files.
        repo.write("tests/fixtures/lint/bad.json", MALFORMED_JSON)
        repo.write(".gitignore", "ignored/\n")
        repo.write("ignored/bad.json", MALFORMED_JSON, track=False)
        # Well-formed files are not reported.
        repo.write("good.json", '{"ok": true}\n')
        repo.write(".github/good.yaml", "ok: true\n")
        return repo

    REPORTED = [
        ".github/workflows/bad.yml",
        "packs/example/tests/bad.yaml",
        "spec.lock",
        "tests/fixtures/other/bad.json",
        "untracked.json",
    ]

    def reported_files(self, stdout):
        return sorted(line.split(":", 1)[0] for line in stdout.splitlines() if line.strip())

    def test_checker_without_arguments_finds_every_malformed_file(self):
        repo = self.plant()
        result = repo.run(sys.executable, "scripts/check_wellformed.py")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.reported_files(result.stdout), self.REPORTED)
        self.assertIn("2/7 files well-formed", result.stderr)

    def test_just_lint_runs_the_checker(self):
        repo = self.plant()
        result = repo.run("just", "lint")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.reported_files(result.stdout), self.REPORTED)


class SyncSpecRecipeTests(unittest.TestCase):
    def setUp(self):
        self.real_vendor_before = snapshot(ROOT / "vendor")

    def tearDown(self):
        self.assertEqual(snapshot(ROOT / "vendor"), self.real_vendor_before, "real vendor/ changed")

    def test_unpinned_prints_adr_015_message(self):
        repo = TempRepo(self)
        repo.write("spec.lock", '{"version": null, "sha256": null}\n')
        result = repo.run("just", "sync-spec")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "spec.lock is unpinned; nothing to sync\n")
        self.assertFalse((repo.path / "vendor").exists())
        self.assertFalse(repo.curl_log.exists(), "curl was called")

    def test_pinned_runs_the_script_without_network(self):
        repo = TempRepo(self)
        repo.write("spec.lock", '{"version": "0.1.0", "sha256": "%s"}\n' % ("a" * 64))
        missing = repo.path / "missing.tar.gz"
        env = dict(repo.env, PDK_SPEC_TARBALL=str(missing))
        result = repo.run("just", "sync-spec", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"sync-spec: PDK_SPEC_TARBALL does not exist: {missing}\n", result.stderr)
        self.assertFalse((repo.path / "vendor" / "spec").exists())
        self.assertFalse(repo.curl_log.exists(), "curl was called")


if __name__ == "__main__":
    unittest.main()
