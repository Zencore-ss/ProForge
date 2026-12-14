"""Master config (.forge.toml) generation. ProForge owns the master config."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from .errors import ProForgeError

MASTER_CONFIG_NAME = ".forge.toml"
PROJECT_FIELDS = ("name", "description", "license", "maintainer", "homepage")


def _pyproject_metadata(root: Path) -> dict[str, str]:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return {}
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ProForgeError(f"cannot read {pyproject}: {exc}") from exc
    project = data.get("project")
    if not isinstance(project, dict):
        return {}
    metadata: dict[str, str] = {}
    for key in ("name", "description"):
        value = project.get(key)
        if isinstance(value, str) and value.strip():
            metadata[key] = value
    license_field = project.get("license")
    if isinstance(license_field, str) and license_field.strip():
        metadata["license"] = license_field
    elif isinstance(license_field, dict):
        text = license_field.get("text")
        if isinstance(text, str) and text.strip():
            metadata["license"] = text
    authors = project.get("authors")
    if isinstance(authors, list) and authors and isinstance(authors[0], dict):
        name = authors[0].get("name")
        email = authors[0].get("email")
        if isinstance(name, str) and name.strip():
            if isinstance(email, str) and email.strip():
                metadata["maintainer"] = f"{name} <{email}>"
            else:
                metadata["maintainer"] = name
    urls = project.get("urls")
    if isinstance(urls, dict):
        for key in ("Homepage", "homepage", "Repository", "repository"):
            value = urls.get(key)
            if isinstance(value, str) and "://" in value:
                metadata["homepage"] = value
                break
    return metadata


def derive_master_config(root: Path) -> dict[str, str]:
    """Derive shared [project] metadata from the project's own files."""
    root = Path(root)
    metadata = _pyproject_metadata(root)
    metadata.setdefault("name", root.name or "project")
    metadata.setdefault("description", f"{metadata['name']} project")
    metadata.setdefault("license", "unknown")
    return {key: metadata[key] for key in PROJECT_FIELDS if key in metadata}


def render_master_config(metadata: dict[str, str]) -> str:
    lines = [
        "# Master config shared by all forges; generated and owned by ProForge.",
        "# Each forge keeps its own config for forge-specific settings.",
        "[project]",
    ]
    for key in PROJECT_FIELDS:
        if key in metadata:
            lines.append(f"{key} = {json.dumps(metadata[key], ensure_ascii=False)}")
    return "\n".join(lines) + "\n"


def write_master_config(root: Path) -> Path:
    """Generate the .forge.toml master config at a project root."""
    root = Path(root)
    if not root.is_dir():
        raise ProForgeError(f"project directory does not exist: {root}")
    target = root / MASTER_CONFIG_NAME
    if target.exists():
        raise ProForgeError(f"refusing to overwrite existing file: {target}")
    target.write_text(
        render_master_config(derive_master_config(root)), encoding="utf-8", newline="\n"
    )
    return target
