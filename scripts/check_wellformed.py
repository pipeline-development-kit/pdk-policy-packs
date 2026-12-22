#!/usr/bin/env python3
"""Lint gate: every JSON and YAML file in the repository must parse.

Usage: check_wellformed.py [PATH ...]

With no paths, checks spec.lock and every *.json, *.yml and *.yaml file that
git tracks or would track (untracked but not ignored), except the deliberately
malformed fixtures under tests/fixtures/lint/. Prints one `path:line:col: message` line
per bad file and exits 1 if any file fails; exits 2 if PyYAML is missing.
"""

import json
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.stderr.write(
        "check_wellformed: PyYAML is not installed; run `just bootstrap` "
        "(installs requirements-dev.txt)\n"
    )
    sys.exit(2)

ROOT = Path(__file__).resolve().parent.parent
SUFFIXES = {".json", ".yml", ".yaml"}
JSON_NAMES = {"spec.lock"}  # JSON files without a .json suffix
EXCLUDED_PREFIXES = ("tests/fixtures/lint/",)


def repo_files():
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    for rel in sorted(set(filter(None, out.split("\0")))):
        wanted = Path(rel).suffix in SUFFIXES or Path(rel).name in JSON_NAMES
        if wanted and not rel.startswith(EXCLUDED_PREFIXES):
            if (ROOT / rel).is_file():
                yield ROOT / rel


def display(path):
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def check(path):
    """Returns None if the file parses, else (line, column, message), 1-based."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json" or path.name in JSON_NAMES:
        try:
            json.loads(text)
        except json.JSONDecodeError as err:
            return err.lineno, err.colno, err.msg
    else:
        try:
            list(yaml.safe_load_all(text))
        except yaml.YAMLError as err:
            mark = getattr(err, "problem_mark", None)
            line, col = (mark.line + 1, mark.column + 1) if mark else (1, 1)
            message = getattr(err, "problem", None) or str(err)
            return line, col, message
    return None


def main(argv):
    paths = [Path(p) for p in argv] if argv else list(repo_files())
    failed = 0
    for path in paths:
        try:
            problem = check(path)
        except (OSError, UnicodeDecodeError) as err:
            problem = (1, 1, str(err))
        if problem:
            failed += 1
            line, col, message = problem
            print(f"{display(path)}:{line}:{col}: {message}")
    print(f"check_wellformed: {len(paths) - failed}/{len(paths)} files well-formed", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
