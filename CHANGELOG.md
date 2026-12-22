# Changelog

## [Unreleased]

### Added

- Combined package release orchestration through SVF, PKGForge, Git, and GitHub.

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
