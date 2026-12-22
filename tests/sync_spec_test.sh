#!/bin/sh
# WP-01 acceptance tests for scripts/sync-spec.sh (pdk-spec ADR 015).
# No network: a stub curl that fails if called sits first on PATH, and every
# tarball is built at test time and passed through PDK_SPEC_TARBALL.
set -u

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
script="$here/../scripts/sync-spec.sh"

work=$(mktemp -d "${TMPDIR:-/tmp}/sync-spec-test.XXXXXX")
trap 'rm -rf "$work"' EXIT INT TERM

# Stub curl: records each argument on its own line, then fails.
mkdir -p "$work/bin"
cat > "$work/bin/curl" <<'EOF'
#!/bin/sh
for arg in "$@"; do printf '%s\n' "$arg"; done >> "$CURL_LOG"
exit 97
EOF
chmod +x "$work/bin/curl"
PATH="$work/bin:$PATH"
CURL_LOG="$work/curl.log"
export PATH CURL_LOG
# Keep macOS tar from adding AppleDouble (._*) entries to test archives.
COPYFILE_DISABLE=1
export COPYFILE_DISABLE
unset PDK_SPEC_TARBALL  # the download test relies on it being unset

failures=0
total=0

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

# new_repo: prints the path of a fresh consumer repository holding the script.
new_repo() {
  repo=$(mktemp -d "$work/repo.XXXXXX")
  mkdir -p "$repo/scripts"
  if [ -f "$script" ]; then cp "$script" "$repo/scripts/sync-spec.sh"; fi
  printf '%s\n' "$repo"
}

# write_lock REPO VERSION SHA256: each value is a JSON literal (null or "...").
write_lock() {
  printf '{"version": %s, "sha256": %s}\n' "$2" "$3" > "$1/spec.lock"
}

# seed_vendor REPO: puts an existing vendored spec in place, including a stale file.
seed_vendor() {
  mkdir -p "$1/vendor/spec/schema" "$1/vendor/spec/conformance"
  echo '{"old": true}' > "$1/vendor/spec/schema/old.json"
  echo 'stale' > "$1/vendor/spec/stale.txt"
}

# manifest DIR: every path plus a checksum of every file, sorted.
manifest() {
  (cd "$1" && find . -print | LC_ALL=C sort && find . -type f -exec cksum {} + | LC_ALL=C sort)
}

# build_tarball OUT: a pdk-spec release tarball with no top-level directory.
build_tarball() {
  src="$work/src.$$"
  rm -rf "$src"
  mkdir -p "$src/schema/ir" "$src/conformance/ir/basic"
  echo '{"$id": "ir/v1"}' > "$src/schema/ir/v1.json"
  echo '{"pipelines": []}' > "$src/conformance/ir/basic/ir.json"
  echo '# basic' > "$src/conformance/ir/basic/README.md"
  (cd "$src" && tar -cf - schema conformance) | gzip -c > "$1"
  manifest "$src" > "$1.manifest"
  rm -rf "$src"
}

run_sync() {
  (cd "$1" && sh scripts/sync-spec.sh) > "$work/out" 2> "$work/err"
}

# check TEST [curl-expected]: runs TEST; unless curl-expected is given, also
# fails the test if curl was called at all.
check() {
  total=$((total + 1))
  : > "$CURL_LOG"
  # Not inside `if`: errexit would be ignored there, hiding failed assertions.
  ( set -e; "$1" )
  rc=$?
  if [ "$rc" -eq 0 ] && { [ "${2:-}" = curl-expected ] || [ ! -s "$CURL_LOG" ]; }; then
    echo "ok   $1"
  else
    [ -s "$CURL_LOG" ] && echo "     curl was called with: $(tr '\n' ' ' < "$CURL_LOG")"
    echo "FAIL $1"
    sed 's/^/     stdout: /' "$work/out" 2>/dev/null
    sed 's/^/     stderr: /' "$work/err" 2>/dev/null
    failures=$((failures + 1))
  fi
}

unpinned_is_noop() {
  repo=$(new_repo)
  write_lock "$repo" null null
  run_sync "$repo"
  [ "$(cat "$work/out")" = "spec.lock is unpinned; nothing to sync" ]
  [ ! -e "$repo/vendor" ]
}

half_pinned_version_only_fails_vendor_untouched() {
  repo=$(new_repo)
  seed_vendor "$repo"
  before=$(manifest "$repo/vendor/spec")
  build_tarball "$work/t.tar.gz"
  write_lock "$repo" '"0.1.0"' null
  if PDK_SPEC_TARBALL="$work/t.tar.gz" run_sync "$repo"; then return 1; fi
  [ "$(cat "$work/err")" = 'sync-spec: spec.lock: "sha256" must be 64 lowercase hex characters when pinned (got: null)' ]
  [ "$(manifest "$repo/vendor/spec")" = "$before" ]
}

half_pinned_sha_only_fails_vendor_untouched() {
  repo=$(new_repo)
  seed_vendor "$repo"
  before=$(manifest "$repo/vendor/spec")
  build_tarball "$work/t.tar.gz"
  write_lock "$repo" null "\"$(sha256_of "$work/t.tar.gz")\""
  if PDK_SPEC_TARBALL="$work/t.tar.gz" run_sync "$repo"; then return 1; fi
  [ "$(cat "$work/err")" = 'sync-spec: spec.lock: "version" must be a semver string when pinned (got: null)' ]
  [ "$(manifest "$repo/vendor/spec")" = "$before" ]
}

missing_tarball_fails_vendor_untouched() {
  repo=$(new_repo)
  seed_vendor "$repo"
  before=$(manifest "$repo/vendor/spec")
  write_lock "$repo" '"0.1.0"' "\"$(printf 'a%.0s' $(seq 64))\""
  if PDK_SPEC_TARBALL="$work/does-not-exist.tar.gz" run_sync "$repo"; then return 1; fi
  [ "$(cat "$work/err")" = "sync-spec: PDK_SPEC_TARBALL does not exist: $work/does-not-exist.tar.gz" ]
  [ "$(manifest "$repo/vendor/spec")" = "$before" ]
}

checksum_mismatch_fails_vendor_untouched() {
  repo=$(new_repo)
  seed_vendor "$repo"
  before=$(manifest "$repo/vendor/spec")
  build_tarball "$work/t.tar.gz"
  zeros=$(printf '0%.0s' $(seq 64))
  write_lock "$repo" '"0.1.0"' "\"$zeros\""
  if PDK_SPEC_TARBALL="$work/t.tar.gz" run_sync "$repo"; then return 1; fi
  [ "$(cat "$work/err")" = "sync-spec: checksum mismatch for pdk-spec 0.1.0: spec.lock expects $zeros, tarball is $(sha256_of "$work/t.tar.gz")" ]
  [ "$(manifest "$repo/vendor/spec")" = "$before" ]
}

failure_without_prior_vendor_leaves_no_vendor_spec() {
  repo=$(new_repo)
  build_tarball "$work/t.tar.gz"
  zeros=$(printf '0%.0s' $(seq 64))
  write_lock "$repo" '"0.1.0"' "\"$zeros\""
  if PDK_SPEC_TARBALL="$work/t.tar.gz" run_sync "$repo"; then return 1; fi
  [ "$(cat "$work/err")" = "sync-spec: checksum mismatch for pdk-spec 0.1.0: spec.lock expects $zeros, tarball is $(sha256_of "$work/t.tar.gz")" ]
  [ ! -e "$repo/vendor/spec" ]
  # No staging directories are left behind either.
  [ -z "$(ls -A "$repo/vendor" 2>/dev/null)" ]
}

uppercase_sha256_is_rejected_vendor_untouched() {
  # spec.lock holds lowercase hex (ADR 015); the right digest in uppercase is still rejected.
  repo=$(new_repo)
  seed_vendor "$repo"
  before=$(manifest "$repo/vendor/spec")
  build_tarball "$work/t.tar.gz"
  upper=$(sha256_of "$work/t.tar.gz" | tr 'a-f' 'A-F')
  write_lock "$repo" '"0.1.0"' "\"$upper\""
  if PDK_SPEC_TARBALL="$work/t.tar.gz" run_sync "$repo"; then return 1; fi
  [ "$(cat "$work/err")" = "sync-spec: spec.lock: \"sha256\" must be 64 lowercase hex characters when pinned (got: $upper)" ]
  [ "$(manifest "$repo/vendor/spec")" = "$before" ]
}

matching_checksum_vendors_exact_contents() {
  repo=$(new_repo)
  seed_vendor "$repo"
  build_tarball "$work/t.tar.gz"
  write_lock "$repo" '"0.1.0"' "\"$(sha256_of "$work/t.tar.gz")\""
  PDK_SPEC_TARBALL="$work/t.tar.gz" run_sync "$repo"
  [ "$(manifest "$repo/vendor/spec")" = "$(cat "$work/t.tar.gz.manifest")" ]
  [ ! -e "$repo/vendor/spec/stale.txt" ]
  [ ! -e "$repo/vendor/spec/schema/old.json" ]
}

download_uses_release_url_and_failure_leaves_vendor_untouched() {
  repo=$(new_repo)
  seed_vendor "$repo"
  before=$(manifest "$repo/vendor/spec")
  write_lock "$repo" '"1.2.3"' "\"$(printf 'a%.0s' $(seq 64))\""
  url="https://github.com/pipeline-development-kit/pdk-spec/releases/download/v1.2.3/pdk-spec-1.2.3.tar.gz"
  if run_sync "$repo"; then return 1; fi
  [ "$(tail -n 1 "$CURL_LOG")" = "$url" ]
  [ "$(cat "$work/err")" = "sync-spec: download failed: $url" ]
  [ "$(manifest "$repo/vendor/spec")" = "$before" ]
}

test_recipe_runs_the_unittest_suite() {
  # Cross-check: the Python suite asserts that `just test` runs this shell suite,
  # and this shell case asserts that `just test` runs the Python suite, so
  # deleting either line from the recipe is caught by the suite that remains.
  just --justfile "$here/../justfile" --dump --dump-format json > "$work/dump.json"
  python3 -I -c '
import json, sys
recipe = json.load(open(sys.argv[1]))["recipes"]["test"]
lines = ["".join(p for p in line if isinstance(p, str)) for line in recipe["body"]]
sys.exit(0 if sys.argv[2] in lines else 1)
' "$work/dump.json" "python3 -m unittest discover -s tests -p 'test_*.py' -v"
}

curl_stub_fails_if_called() {
  # Guards the guard: the stub must be the curl the script would find.
  [ "$(command -v curl)" = "$work/bin/curl" ]
  if curl https://example.invalid 2>/dev/null; then return 1; fi
  [ -s "$CURL_LOG" ]
  : > "$CURL_LOG"
}

check unpinned_is_noop
check half_pinned_version_only_fails_vendor_untouched
check half_pinned_sha_only_fails_vendor_untouched
check missing_tarball_fails_vendor_untouched
check checksum_mismatch_fails_vendor_untouched
check failure_without_prior_vendor_leaves_no_vendor_spec
check uppercase_sha256_is_rejected_vendor_untouched
check matching_checksum_vendors_exact_contents
check download_uses_release_url_and_failure_leaves_vendor_untouched curl-expected
check test_recipe_runs_the_unittest_suite
check curl_stub_fails_if_called

echo "sync-spec: $((total - failures))/$total passed"
[ "$failures" -eq 0 ]
