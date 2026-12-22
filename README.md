# pdk-policy-packs

The built-in Cedar policy packs (`baseline`, `supply-chain`, `data`, `github-hardening`), each with schema fragments and positive and negative tests. The `pdk` CLI embeds a pinned release as `builtin:<name>`.

> Status: not started. Implementation follows the [pdk specification](https://github.com/pipeline-development-kit/pdk-spec/blob/main/docs/spec.md).

Part of the [pipeline-development-kit](https://github.com/pipeline-development-kit) project. The specification, architecture decisions and shared schemas live in [`pdk-spec`](https://github.com/pipeline-development-kit/pdk-spec).

## Work packages owned here

18

## Relevant spec sections

- Spec: Cedar policy engine

## Toolchain

Cedar; tests run with `pdk policy test` against conformance fixtures vendored from `pdk-spec`.

## Licence

Apache-2.0. The `LICENSE` file is added in work package 01.
