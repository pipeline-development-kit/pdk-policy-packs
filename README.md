# pdk-policy-packs

The built-in Cedar policy packs (`baseline`, `supply-chain`, `data`, `github-hardening`), each with schema fragments and positive and negative tests. The `pdk` CLI embeds a pinned release as `builtin:<name>`.

> Status: repository skeleton in place (WP-01); the packs arrive in WP18. Implementation follows the [pdk specification](https://github.com/pipeline-development-kit/pdk-spec/blob/main/docs/spec.md).

Part of the [pipeline-development-kit](https://github.com/pipeline-development-kit) project. The specification, architecture decisions and shared schemas live in [`pdk-spec`](https://github.com/pipeline-development-kit/pdk-spec).

## Work packages owned here

18

## Relevant spec sections

- Spec: Cedar policy engine

## Pack layout

No packs exist yet; they arrive in work package 18. Each pack will be a directory (spec: "Packs shipped in 1.0"):

```text
<pack>/
├─ pack.json          # name, version, Cedar language version, schema fragments
├─ policies/*.cedar   # forbid rules with @id, @severity, @message (optional @fix)
└─ tests/*.yaml       # positive and negative policy tests for `pdk policy test`
```

## Supported `pdk-spec` versions

None pinned yet: `spec.lock` is unpinned until `pdk-spec` v0.1.0 is released.

## Toolchain

Cedar; tests run with `pdk policy test` against conformance fixtures vendored from `pdk-spec`. Until then, the repository needs `just`, Python 3 with `pip`, a POSIX shell, `curl`, `tar`, `gzip`, and `sha256sum` or `shasum`. CI pins just 1.60.0 and Python 3.12.16.

| Recipe | What it does here |
| --- | --- |
| `just bootstrap` | Installs the pinned development tools (`requirements-dev.txt`: PyYAML). |
| `just test`, `just test-all` | Run the Python unit and property tests and the `sync-spec` shell tests. |
| `just lint` | Checks that every JSON and YAML file parses. Cedar validation arrives with `pdk policy validate` in WP18. |
| `just ci` | `lint` then `test-all`: exactly what CI runs after `just bootstrap`. |
| `just golden`, `just e2e`, `just mutants` | Nothing to do yet; each prints that and exits 0. |
| `just sync-spec` | Vendors the `pdk-spec` release pinned in `spec.lock` into `vendor/spec/` (ADR 015). |

`scripts/sync-spec.sh` is a byte-identical copy of pdk-cli's; change it there first.

## Licence

Apache-2.0 (see `LICENSE`).
