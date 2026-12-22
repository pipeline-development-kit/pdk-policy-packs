"""Property test for scripts/sync-spec.sh: syncing is all-or-nothing.

For random release trees and random previously vendored trees:
- with the matching checksum, vendor/spec/ becomes exactly the archive contents;
- with a checksum that differs in one hex digit, vendor/spec/ is left exactly as it was.

The seed is fixed so failures reproduce. No network: PDK_SPEC_TARBALL is always set
and a stub curl that fails is first on PATH.
"""

import hashlib
import io
import os
import random
import shutil
import stat
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "sync-spec.sh"
SEED = 20261222
ITERATIONS = 25
NAME_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789-_."


def random_name(rng):
    name = "".join(rng.choice(NAME_CHARS) for _ in range(rng.randint(1, 12)))
    return name if name not in (".", "..") else "x" + name


def random_tree(rng, top_dirs):
    """Returns {relative path: bytes}, always with files under each top dir."""
    files = {}
    for top in top_dirs:
        for _ in range(rng.randint(1, 6)):
            depth = rng.randint(0, 3)
            parts = [top] + [random_name(rng) for _ in range(depth)] + [random_name(rng) + ".json"]
            files["/".join(parts)] = bytes(rng.getrandbits(8) for _ in range(rng.randint(0, 64)))
    # Drop any file whose path is a prefix directory of another file.
    paths = sorted(files)
    return {p: files[p] for p in paths if not any(q.startswith(p + "/") for q in paths)}


def write_tree(base, files):
    for rel, data in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def read_tree(base):
    return {
        str(p.relative_to(base)).replace(os.sep, "/"): p.read_bytes()
        for p in sorted(base.rglob("*"))
        if p.is_file()
    }


def build_tarball(files, out):
    with tarfile.open(out, "w:gz") as tar:
        for rel in sorted(files):
            info = tarfile.TarInfo(rel)
            info.size = len(files[rel])
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(files[rel]))


def flip_one_digit(rng, hexdigest):
    i = rng.randrange(len(hexdigest))
    other = rng.choice([c for c in "0123456789abcdef" if c != hexdigest[i]])
    return hexdigest[:i] + other + hexdigest[i + 1 :]


class SyncSpecIsAllOrNothing(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sync-spec-prop."))
        self.addCleanup(shutil.rmtree, self.tmp)
        bindir = self.tmp / "bin"
        bindir.mkdir()
        stub = bindir / "curl"
        stub.write_text('#!/bin/sh\necho "curl $*" >> "$CURL_LOG"\nexit 97\n')
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.curl_log = self.tmp / "curl.log"
        self.env = dict(os.environ)
        self.env["PATH"] = f"{bindir}{os.pathsep}{self.env['PATH']}"
        self.env["CURL_LOG"] = str(self.curl_log)

    def make_repo(self, n):
        repo = self.tmp / f"repo{n}"
        (repo / "scripts").mkdir(parents=True)
        shutil.copy(SCRIPT, repo / "scripts" / "sync-spec.sh")
        return repo

    def sync(self, repo, version, sha256, tarball):
        (repo / "spec.lock").write_text(f'{{"version": "{version}", "sha256": "{sha256}"}}\n')
        env = dict(self.env, PDK_SPEC_TARBALL=str(tarball))
        return subprocess.run(
            ["sh", "scripts/sync-spec.sh"], cwd=repo, env=env, capture_output=True, text=True
        )

    def test_sync_is_all_or_nothing(self):
        rng = random.Random(SEED)
        for n in range(ITERATIONS):
            with self.subTest(iteration=n, seed=SEED):
                release = random_tree(rng, ["schema", "conformance"])
                previous = random_tree(rng, ["schema", "conformance", random_name(rng)])
                version = f"{rng.randint(0, 9)}.{rng.randint(0, 20)}.{rng.randint(0, 99)}"
                tarball = self.tmp / f"pdk-spec-{n}.tar.gz"
                build_tarball(release, tarball)
                digest = hashlib.sha256(tarball.read_bytes()).hexdigest()

                repo = self.make_repo(n)
                write_tree(repo / "vendor" / "spec", previous)

                bad = self.sync(repo, version, flip_one_digit(rng, digest), tarball)
                self.assertNotEqual(bad.returncode, 0, bad.stdout)
                self.assertEqual(read_tree(repo / "vendor" / "spec"), previous)

                good = self.sync(repo, version, digest, tarball)
                self.assertEqual(good.returncode, 0, good.stderr)
                self.assertEqual(read_tree(repo / "vendor" / "spec"), release)

        self.assertFalse(self.curl_log.exists(), "sync-spec must not call curl in tests")


if __name__ == "__main__":
    unittest.main()
