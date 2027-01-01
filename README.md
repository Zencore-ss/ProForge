# ProForge

ProForge is the integration and orchestration layer between **SemVer Forge (SVF)** and **pkgForge (PGF)**.

SVF and PGF remain independent engines. They do not import or depend on ProForge. ProForge knows about both and coordinates them as a higher-level project control center.

## Terminal output

Run `proforge list` for names or `proforge status` for versions, sync issues and
package validation. Use `proforge --verbose status` for paths and individual checks.
Color is automatic on terminals. Set `NO_COLOR=1` to disable it.

Put global flags before the command. Use `proforge --json status` for the full
report in scripts. Use `--debug` for diagnostics on stderr. Interactive SVF
prompts stay on stderr. With `version` or `up`, SVF returns structured version
details to ProForge only when writes are preauthorized with `--yes`.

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
(`.semver-forge.toml`, `pkgforge.toml`) for forge-specific settings; the forges
remain individually usable without ProForge and read `.forge.toml` when present.

## Connecting a project to both engines

Start in the project root. Create only the files you need. Check existing files
first, especially if you already have a legacy JSON manifest.

| Command | What it does |
| --- | --- |
| `proforge init .` | Creates shared metadata in `.forge.toml`. |
| `svf init` | Sets up version tracking in `.semver-forge.toml`. |
| `pkgforge init` | Writes a starter `pkgforge.toml` from current project metadata. |
| `pkgforge validate pkgforge.toml` | Checks the saved manifest against schema and semantic rules. |
| `svf sync --discover` | Registers recognized targets and writes the canonical version to them. |
| `proforge register .` | Records the project and its manifest paths in the registry. |
| `proforge status .` | Checks SVF state and validates registered manifests with pkgForge. |

Review the starter before building. For Termux use `[TARGETS.DEBIAN]` with
`PROFILE = "termux"`, set `FILES_DIR` relative to the manifest and list the files
to package in `[[TARGETS.DEBIAN.DATA_FILES]]`. Map runtime dependencies to
native package names. The Debian backend handles both Debian and Termux.
`pkgforge generate pkgforge.toml --backend debian --output generated` produces
definitions for review. `proforge build . --manifest pkgforge.toml --backend debian`
runs validation and the native build, which requires the platform builder.
A standalone YAML recipe for `termux-create-package` is a separate build path.

Registration and version synchronization are separate. SVF recognizes the exact
filename `pkgforge.toml` during discovery. For a named manifest, add an entry
like this to the existing `[sync].targets` array and run `svf sync`:

```toml
{ type = "toml", file = "packaging/app.pkgforge.toml", key = "PROJECT.VERSION" }
```

Commit the reviewed project changes before running `proforge update .`.
When SVF advances the version, ProForge checks every selected manifest against
the new version before starting any build. A mismatch stops packaging. SVF's
changes remain on disk. Correct the sync targets, run `svf sync`, and retry
with `proforge build` because a second update may see no new commits.

## Registry

The default registry is:

`$XDG_CONFIG_HOME/proforge/projects.toml`

or:

`~/.config/proforge/projects.toml`

Register a project:

```sh
proforge register /path/to/project
```

Registration records the project path, its `.semver-forge.toml`/legacy config when present, its `.forge.toml` master config when present (the shared per-project config all forges read; it wins for the project name), and discovered `pkgforge.toml` or `*.pkgforge.toml` manifests. Legacy JSON equivalents also work. Run `proforge register .` again after adding or renaming manifests. Select one with `--manifest` if the project includes multiple examples or formats.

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
proforge build my-project --manifest packaging/example.pkgforge.toml
```

Only PGF-supported native build backends are invoked by the initial integration: Debian and Arch. Other PGF targets remain PGF-owned and are not falsely treated as buildable by ProForge.

## Project update

The first meaningful orchestration workflow is:

```text
SVF check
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
proforge --json update my-project --yes
```

Without `--yes`, SVF retains its normal interactive authorization behavior. With `--yes`, the workflow is suitable for scripts and automation.

`update` does not mean "run everything." It is one defined lifecycle operation. Future workflows should be added as explicit logical operations rather than turning ProForge into a wrapper around every command exposed by either engine.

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

SVF owns version synchronization and release-version state.

PGF owns package metadata, manifests, generation, native package construction, and artifact inspection.

ProForge owns the relationship and workflow between them.

That separation is deliberate. If an SVF or PGF feature changes the integration contract, ProForge should be updated with it. If a feature is internal to an engine and does not affect orchestration, ProForge should not grow needless coupling.

## Development

```sh
python -m pytest
```

The initial test suite covers the persistent registry and project discovery. Engine execution is deliberately kept behind small subprocess adapters so the two engines remain independently usable and replaceable.

## Roadmap

- CLI orchestration and registry: initial implementation.
- Richer project/package status and artifact history.
- Explicit release lifecycle operations.
- TUI on top of the same orchestration API.
