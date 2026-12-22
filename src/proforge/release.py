"""Package release orchestration owned by ProForge."""

from __future__ import annotations

import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from .engine import build_project, load_manifest, svf_check, SVF_COMMAND
from .errors import EngineError


def _run(command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        raise EngineError(f"cannot execute {command[0]!r}: {exc}") from exc


def _checked(command: list[str], root: Path, label: str) -> subprocess.CompletedProcess[str]:
    result = _run(command, root)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no diagnostic output"
        raise EngineError(f"{label} failed ({result.returncode}): {detail}")
    return result


def _svf_config(project: dict[str, Any], root: Path) -> dict[str, Any]:
    configured = project.get("svf_config")
    if not configured:
        raise EngineError(f"project is not managed by SemVer Forge: {project['name']}")
    path = root / configured
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise EngineError(f"cannot read SemVer Forge configuration {path}: {exc}") from exc


def _inside_project(root: Path, relative: str, setting: str) -> Path:
    path = Path(relative)
    if path.is_absolute():
        raise EngineError(f"{setting} must be a relative path inside the project")
    resolved = (root / path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise EngineError(f"{setting} must resolve inside the project directory") from exc
    return resolved


def _section_body(text: str, heading: str) -> str | None:
    lines = text.splitlines()
    matches = [i for i, line in enumerate(lines) if line.strip() == heading]
    if len(matches) > 1:
        raise EngineError(f"changelog contains duplicate section: {heading}")
    if not matches:
        return None
    start = matches[0] + 1
    end = next(
        (i for i in range(start, len(lines)) if lines[i].startswith("## ")),
        len(lines),
    )
    return "\n".join(lines[start:end]).strip()


def _has_previous_release(text: str) -> bool:
    return any(
        re.match(r"^## \[(?!Unreleased\])[^\]]+\]", line)
        for line in text.splitlines()
    )


def _entry_start(lines: list[str]) -> int | None:
    for index, line in enumerate(lines):
        if line.startswith("## [Unreleased]") or line.startswith("### ") or line.startswith("- "):
            return index
    return None


def _release_notes(text: str, version: str) -> str:
    target = _section_body(text, f"## [{version}]")
    if target is not None:
        return target

    if _has_previous_release(text):
        unreleased = _section_body(text, "## [Unreleased]")
        if unreleased is None:
            raise EngineError("changelog has previous releases but no [Unreleased] section")
        return unreleased

    lines = text.splitlines()
    start = _entry_start(lines)
    if start is None:
        return ""
    entries = lines[start:]
    if entries and entries[0].startswith("## [Unreleased]"):
        entries = entries[1:]
    return "\n".join(entries).strip()


def _finalize_changelog(text: str, version: str, notes: str) -> str:
    version_heading = f"## [{version}]"
    if any(line.strip() == version_heading for line in text.splitlines()):
        return text

    lines = text.splitlines()
    if _has_previous_release(text):
        unreleased_heading = "## [Unreleased]"
        matches = [i for i, line in enumerate(lines) if line.strip() == unreleased_heading]
        if len(matches) != 1:
            raise EngineError("expected exactly one [Unreleased] section in changelog")
        start = matches[0]
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
            len(lines),
        )
        historical = lines[end:]
        header = lines[:start]
    else:
        start = _entry_start(lines)
        if start is None:
            header = lines
            notes = notes.strip()
        else:
            header = lines[:start]
            existing_entries = lines[start:]
            if existing_entries and existing_entries[0].startswith("## [Unreleased]"):
                existing_entries = existing_entries[1:]
            if not notes.strip():
                notes = "\n".join(existing_entries).strip()
        historical = []

    parts = ["\n".join(header).rstrip(), "## [Unreleased]", "", version_heading, ""]
    if notes.strip():
        parts.append(notes.strip())
    parts.extend(["", *historical])
    return "\n".join(parts).rstrip() + "\n"


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return _run(["git", *arguments], root)


def _require_clean_tree(root: Path) -> None:
    result = _checked(["git", "status", "--porcelain"], root, "git status")
    if result.stdout.strip():
        raise EngineError("release requires a clean Git working tree")


def _verify_manifest_versions(
    project: dict[str, Any],
    root: Path,
    version: str,
    manifest: str | None,
) -> list[Path]:
    selected = [manifest] if manifest else project.get("manifests", [])
    if not selected:
        raise EngineError(f"project has no registered PKGForge manifests: {project['name']}")

    paths = []
    for relative in selected:
        path = Path(relative)
        if not path.is_absolute():
            path = root / path
        path = path.resolve()
        if not path.is_file():
            raise EngineError(f"PKGForge manifest does not exist: {path}")
        data = load_manifest(path)
        actual = data["PROJECT"]["VERSION"]
        if actual != version:
            raise EngineError(
                f"manifest version mismatch in {path}: {actual!r}; "
                f"SVF canonical version is {version!r}. Configure this manifest as an SVF sync target."
            )
        paths.append(path)
    return paths


def release_project(
    project: dict[str, Any],
    *,
    manifest: str | None = None,
    backend: str | None = None,
    output: Path | None = None,
    yes: bool = False,
) -> dict[str, Any]:
    """Build, tag, push, and publish one version-matched package release."""
    root = Path(project["path"]).expanduser().resolve()
    _require_clean_tree(root)

    gh = shutil.which("gh")
    if not gh:
        raise EngineError("GitHub CLI 'gh' is required to publish package releases")
    _checked([gh, "auth", "status"], root, "GitHub CLI authentication")
    remote = _git(root, "remote", "get-url", "origin")
    if remote.returncode != 0 or not remote.stdout.strip():
        raise EngineError("release requires a Git remote named 'origin'")

    report = svf_check(root)
    canonical = report.get("canonical", {})
    version = canonical.get("version")
    if canonical.get("status") != "valid" or not version:
        detail = canonical.get("error") or canonical.get("status") or "unknown version state"
        raise EngineError(f"SVF canonical version is not valid: {detail}")

    settings = _svf_config(project, root)
    git_settings = settings.get("git", {})
    release_settings = settings.get("release", {})
    prefix = git_settings.get("tag_prefix", "v")
    tag = f"{prefix}{version}"
    notes_name = release_settings.get("notes_file", "CHANGELOG.md")
    changelog = _inside_project(root, notes_name, "release.notes_file")

    if not yes:
        try:
            answer = input(
                f"Build package(s), create tag {tag}, push it, and publish a GitHub Release? [y/N] "
            ).strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            raise EngineError("package release cancelled")

    _checked(
        [SVF_COMMAND, "--project", str(root), "--json", "sync", "--yes"],
        root,
        "svf sync",
    )
    _checked(
        [SVF_COMMAND, "--project", str(root), "--json", "changelog", "--yes"],
        root,
        "svf changelog",
    )

    current_report = svf_check(root)
    current_version = current_report.get("canonical", {}).get("version")
    if current_version != version:
        raise EngineError(
            f"canonical version changed during release preparation: {version} -> {current_version}"
        )

    manifest_paths = _verify_manifest_versions(project, root, version, manifest)
    changelog_text = changelog.read_text(encoding="utf-8") if changelog.is_file() else ""
    notes = _release_notes(changelog_text, version)
    if not notes:
        notes = "No changelog entries were recorded for this release."

    builds = build_project(
        project,
        manifest=manifest,
        backend=backend,
        output=output,
    )
    artifacts = []
    for build in builds:
        artifact = Path(build["result"]).expanduser().resolve()
        if not artifact.is_file():
            raise EngineError(f"package build did not produce an artifact: {artifact}")
        artifacts.append(artifact)
    if not artifacts:
        raise EngineError("no package artifacts were produced; no release tag will be created")

    tag_check = _git(root, "rev-parse", "--verify", f"refs/tags/{tag}")
    tag_exists = tag_check.returncode == 0
    if tag_exists:
        tagged_commit = _git(root, "rev-list", "-n", "1", tag).stdout.strip()
        head = _git(root, "rev-parse", "HEAD").stdout.strip()
        if tagged_commit != head:
            raise EngineError(
                f"tag {tag} already exists but does not point to current HEAD; refusing to move it"
            )
    else:
        finalized = _finalize_changelog(changelog_text, version, notes)
        if finalized != changelog_text:
            changelog.write_text(finalized, encoding="utf-8", newline="\n")
        changelog_relative = str(changelog.relative_to(root))
        _checked(["git", "add", "-u"], root, "stage synchronized version files")
        _checked(["git", "add", "--", changelog_relative], root, "stage release changelog")
        staged = _git(root, "diff", "--cached", "--quiet")
        if staged.returncode == 1:
            _checked(["git", "commit", "-m", f"docs(changelog): release {version}"], root, "release metadata commit")
        elif staged.returncode != 0:
            raise EngineError("could not inspect staged release metadata")
        _checked(["git", "tag", "-a", tag, "-m", f"Release {version}"], root, "create release tag")

    _checked(["git", "push", "origin", tag], root, "push release tag")

    existing_release = _run([gh, "release", "view", tag, "--json", "url"], root)
    if existing_release.returncode == 0:
        for artifact in artifacts:
            _checked(
                [gh, "release", "upload", tag, str(artifact), "--clobber"],
                root,
                "upload release artifact",
            )
        release_url = existing_release.stdout.strip()
        publication = "updated_existing_release"
    else:
        created = _checked(
            [
                gh,
                "release",
                "create",
                tag,
                *(str(artifact) for artifact in artifacts),
                "--title",
                f"{project['name']} {version}",
                "--notes",
                notes,
                "--verify-tag",
            ],
            root,
            "create GitHub Release",
        )
        release_url = created.stdout.strip()
        publication = "published"

    return {
        "status": publication,
        "project": project["name"],
        "version": version,
        "tag": tag,
        "tag_pushed": True,
        "github_release": release_url,
        "artifacts": [str(path) for path in artifacts],
        "changelog": str(changelog),
        "notes": notes,
        "builds": builds,
        "manifest_paths": [str(path) for path in manifest_paths],
    }
