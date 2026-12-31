"""Persistent local project registry."""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path
from typing import Any

from .errors import RegistryError

REGISTRY_VERSION = 1
MANIFEST_NAMES = ("pkgforge.toml", "pkgforge.json")
MANIFEST_SUFFIXES = tuple("." + name for name in MANIFEST_NAMES)
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
}


def default_registry_path() -> Path:
    override = os.environ.get("PROFORGE_REGISTRY")
    if override:
        return Path(override).expanduser()
    config_home = Path(
        os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
    ).expanduser()
    return config_home / "proforge" / "projects.toml"


def _config_name(path: Path | None) -> str | None:
    if path and path.is_file():
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            name = data.get("project", {}).get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
        except (OSError, tomllib.TOMLDecodeError):
            pass
    return None


def _project_name(root: Path, svf_config: Path | None, master_config: Path | None) -> str:
    return (
        _config_name(master_config)
        or _config_name(svf_config)
        or root.name
    )


def discover_manifests(root: Path) -> list[str]:
    found: list[str] = []
    for current, dirs, filenames in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        base = Path(current)
        for filename in filenames:
            if filename in MANIFEST_NAMES or filename.endswith(MANIFEST_SUFFIXES):
                found.append(str((base / filename).relative_to(root)))
    return sorted(set(found))


def inspect_project(root: Path) -> dict[str, Any]:
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise RegistryError(f"project directory does not exist: {root}")

    svf_config = None
    for candidate in (".semver-forge.toml", "semver-forge.toml"):
        path = root / candidate
        if path.is_file():
            svf_config = path
            break

    master_config = root / ".forge.toml"
    if not master_config.is_file():
        master_config = None

    return {
        "name": _project_name(root, svf_config, master_config),
        "path": str(root),
        "svf_config": str(svf_config.relative_to(root)) if svf_config else None,
        "master_config": str(master_config.relative_to(root)) if master_config else None,
        "manifests": discover_manifests(root),
    }


def load_registry(path: Path | None = None) -> dict[str, Any]:
    path = (path or default_registry_path()).expanduser()
    if not path.exists():
        return {"registry": {"version": REGISTRY_VERSION}, "projects": []}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise RegistryError(f"cannot read registry {path}: {exc}") from exc

    version = data.get("registry", {}).get("version", REGISTRY_VERSION)
    projects = data.get("projects", [])
    if not isinstance(version, int) or version != REGISTRY_VERSION:
        raise RegistryError(f"unsupported registry version: {version!r}")
    if not isinstance(projects, list):
        raise RegistryError("registry projects must be an array")
    return {"registry": {"version": version}, "projects": projects}


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def save_registry(data: dict[str, Any], path: Path | None = None) -> Path:
    path = (path or default_registry_path()).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = ["[registry]", f"version = {REGISTRY_VERSION}", ""]
    for project in data.get("projects", []):
        lines.append("[[projects]]")
        for key in ("name", "path", "svf_config", "master_config"):
            value = project.get(key)
            if value is not None:
                lines.append(f"{key} = {_toml_string(str(value))}")
        lines.append("manifests = [")
        for manifest in project.get("manifests", []):
            lines.append(f"  {_toml_string(str(manifest))},")
        lines.extend(["]", ""])

    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return path


def register_project(
    root: Path,
    *,
    name: str | None = None,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    info = inspect_project(root)
    if name:
        info["name"] = name
    data = load_registry(registry_path)
    projects = data["projects"]

    normalized = str(root.expanduser().resolve())
    projects[:] = [p for p in projects if str(p.get("path", "")) != normalized]
    projects.append(info)
    projects.sort(key=lambda p: str(p.get("name", "")).lower())
    save_registry(data, registry_path)
    return info


def remove_project(name_or_path: str, registry_path: Path | None = None) -> dict[str, Any]:
    data = load_registry(registry_path)
    needle = str(Path(name_or_path).expanduser().resolve())
    removed = [
        p for p in data["projects"]
        if p.get("name") == name_or_path or p.get("path") == needle
    ]
    if not removed:
        raise RegistryError(f"project is not registered: {name_or_path}")
    data["projects"][:] = [p for p in data["projects"] if p not in removed]
    save_registry(data, registry_path)
    return removed[0]


def get_project(name_or_path: str, registry_path: Path | None = None) -> dict[str, Any]:
    data = load_registry(registry_path)
    needle = str(Path(name_or_path).expanduser().resolve())
    for project in data["projects"]:
        if project.get("name") == name_or_path or project.get("path") == needle:
            return project
    raise RegistryError(f"project is not registered: {name_or_path}")
