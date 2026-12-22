# ProForge

ProForge is the integration and orchestration layer between **SemVer Forge (SVF)** and **pkgForge (PGF)**.

SVF and PGF remain independent engines. They do not import or depend on ProForge. ProForge knows about both and coordinates them as a higher-level project control center.

## What ProForge owns

- A local registry of projects managed by SVF.
- The relationship between a project and its pkgForge manifests.
- Project-level status across both engines.
- Version advancement through SVF.
- Package builds through PGF.
- Higher-level workflows such as `update`.

The first implementation is CLI-first. A TUI can consume the same registry and orchestration layer later without changing the engine contracts.

## Installation

Requires Python 3.11+.

```sh
python -m pip install -e .
proforge --help
```

ProForge expects `svf` and `pkgforge` to be installed and available on `PATH`. For development or alternate installations, `PROFORGE_SVF`, `PROFORGE_PKGFORGE`, and `PROFORGE_REGISTRY` can override their executable and registry locations.

## Master config

ProForge owns the master config: `.forge.toml` at the project root, the shared
per-project file that every forge reads for common package metadata. Generate it
with:

```sh
proforge init /path/to/project
```

`init` derives `[project]` metadata (name, description, license, maintainer,
homepage) from the project's own files such as `pyproject.toml` and refuses to
overwrite an existing `.forge.toml`. Each forge keeps its own config
(`.semver-forge.toml`, `pkgforge.json`) for forge-specific settings; the forges
remain individually usable without ProForge and read `.forge.toml` when present.

## Registry

The default registry is:

`$XDG_CONFIG_HOME/proforge/projects.toml`

or:

`~/.config/proforge/projects.toml`

Register a project:

```sh
proforge register /path/to/project
```

Registration records the project path, its `.semver-forge.toml`/legacy config when present, its `.forge.toml` master config when present (the shared per-project config all forges read; it wins for the project name), and discovered `pkgforge.json` or `*.pkgforge.json` manifests.

```sh
proforge list
proforge status
proforge status my-project
proforge remove my-project
```

The registry is intentionally separate from the projects it tracks. It is a catalog, not another source of version truth.

## Versioning

ProForge delegates version decisions to SVF:

```sh
proforge version my-project
proforge version my-project --yes
```

`proforge up` is an alias for `proforge version`.

No version logic is duplicated in ProForge.

## Building

ProForge delegates package construction to PGF:

```sh
proforge build my-project
proforge build my-project --backend debian
proforge build my-project --manifest packaging/example.pkgforge.json
```

Only PGF-supported native build backends are invoked by the initial integration: Debian and Arch. Other PGF targets remain PGF-owned and are not falsely treated as buildable by ProForge.

## Project update

The first meaningful orchestration workflow is:

```text
SVF status
    |
SVF next
    |
version changed?
    |
   yes
    |
PGF validate + build
```

Run it with:

```sh
proforge update my-project
proforge update my-project --yes
proforge update my-project --yes --json
```

Without `--yes`, SVF retains its normal interactive authorization behavior. With `--yes`, the workflow is suitable for scripts and automation.

`update` does not mean "run everything." It is one defined lifecycle operation. Future workflows should be added as explicit logical operations rather than turning ProForge into a wrapper around every command exposed by either engine.

## Package release

A package release is one operation owned by ProForge:

```sh
proforge release my-project
proforge release my-project --yes
proforge release my-project --backend debian
```

The command reads the canonical version from SVF, synchronizes configured version targets, and asks SVF to bring the changelog's `[Unreleased]` section up to date. When a previous versioned changelog entry exists, that unreleased section supplies the release notes. For a project's first release, all existing changelog entries are included.

ProForge then validates each selected manifest's version against the canonical SVF version, builds packages through PKGForge, and requires real artifact files before it creates a tag. Only after a successful build does it finalize and commit the changelog, create the matching Git tag, push the tag to `origin`, and publish a GitHub Release with the package artifacts attached.

A missing artifact, failed build, version mismatch, missing `gh` executable, unauthenticated GitHub CLI, missing `origin` remote, or dirty starting working tree stops the release. A tag by itself is not reported as a completed package release.

The release workflow requires Git, SVF, PKGForge, and the authenticated GitHub CLI (`gh`). Package releases are supported for the Debian and Arch backends currently integrated by ProForge.

## Design boundary

```text
                    +----------------+
                    |    ProForge    |
                    | orchestration  |
                    +-------+--------+
                            |
                 +----------+----------+
                 |                     |
                 v                     v
          +-------------+       +-------------+
          | SemVer Forge|       |  pkgForge   |
          | versioning  |       | packaging   |
          +-------------+       +-------------+
```

SVF owns canonical version selection, version synchronization, and changelog maintenance.

PGF owns package metadata, manifests, generation, native package construction, and artifact inspection.

ProForge owns the relationship and workflow between them, including Git tagging and GitHub package-release publication.

That separation is deliberate. If an SVF or PGF feature changes the integration contract, ProForge should be updated with it. If a feature is internal to an engine and does not affect orchestration, ProForge should not grow needless coupling.

## Development

```sh
python -m pytest
```

The initial test suite covers the persistent registry and project discovery. Engine execution is deliberately kept behind small subprocess adapters so the two engines remain independently usable and replaceable.

## Roadmap

- CLI orchestration and registry: initial implementation.
- Richer project/package status and artifact history.
- Combined package release through SVF, PKGForge, Git, and GitHub.
- TUI on top of the same orchestration API.
