# Changelog

## [0.3.0]

### Features

- summarize forge results by default and reserve JSON for --json (c60ad965)
- discover and build pkgForge TOML manifests (95c33677)

### Fixes

- parse SVF next results after write notices and isolate prompts (0be8bc0a)

### Maintenance

- bump ProForge to 0.2.0 (afce2146)


## [0.2.0]

### Features

- add proforge init to generate the master config (688c163f)
- generate .forge.toml master config from project files (179e1667)
- add ProForge's own root master config (badbeb94)
- record and prefer .forge.toml master config for projects (6381dc8c)

### Documentation

- document proforge init as master config owner (7acc1646)
- document .forge.toml master config in project registry (123cb3d6)

### Maintenance

- cover master config derivation, generation, and overwrite refusal (22b8f7c8)
- cover master config recording and name precedence (a56bdde5)
- initialize SemVer Forge project configuration (7f3f680a)


All notable changes to ProForge are documented here.

## [0.1.0] - 2026-11-28

### Added

- Initial ProForge integration layer.
- Local project registry for tracking SemVer Forge projects and pkgForge manifests.
- Read-only project status through `svf check` and `pkgforge validate`.
- Version advancement through SemVer Forge.
- Package builds through pkgForge for supported Debian and Arch targets.
- `update` orchestration that builds packages only when the project version changes.
- JSON output and automation-friendly `--yes` support.
