from proforge.release import _finalize_changelog, _release_notes


def test_release_notes_use_unreleased_after_previous_release() -> None:
    changelog = """# Changelog

## [Unreleased]

### Added

- New package workflow.

## [1.0.0]

### Added

- Initial release.
"""
    assert _release_notes(changelog, "1.1.0") == "### Added\n\n- New package workflow."
    finalized = _finalize_changelog(
        changelog,
        "1.1.0",
        "### Added\n\n- New package workflow.",
    )
    assert "## [Unreleased]\n\n## [1.1.0]" in finalized
    assert "## [1.0.0]" in finalized
    assert finalized.index("## [1.1.0]") < finalized.index("## [1.0.0]")


def test_first_release_uses_all_changelog_entries() -> None:
    changelog = """# Changelog

All notable changes are documented here.

## [Unreleased]

### Added

- First package workflow.

### Fixed

- Initial artifact validation.
"""
    notes = _release_notes(changelog, "0.1.0")
    assert "First package workflow." in notes
    assert "Initial artifact validation." in notes
    finalized = _finalize_changelog(changelog, "0.1.0", notes)
    assert "## [Unreleased]\n\n## [0.1.0]" in finalized
    assert "First package workflow." in finalized
    assert "Initial artifact validation." in finalized


def test_existing_version_section_supports_release_retry() -> None:
    changelog = """# Changelog

## [Unreleased]

## [1.2.0]

### Added

- Published artifact.
"""
    assert _release_notes(changelog, "1.2.0") == "### Added\n\n- Published artifact."
