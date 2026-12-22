"""Adapters that orchestrate the standalone forge engines."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Sequence

from .errors import EngineError

SVF_COMMAND = os.environ.get("PROFORGE_SVF", "svf")
PKGFORGE_COMMAND = os.environ.get("PROFORGE_PKGFORGE", "pkgforge")


def _run(
    command: Sequence[str],
    *,
    cwd: Path,
    capture: bool = False,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(command),
            cwd=cwd,
            text=True,
            capture_output=capture,
            check=False,
        )
    except OSError as exc:
        raise EngineError(f"cannot execute {command[0]!r}: {exc}") from exc


def _json_result(result: subprocess.CompletedProcess[str], engine: str) -> dict[str, Any]:
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no diagnostic output"
        raise EngineError(f"{engine} failed ({result.returncode}): {detail}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise EngineError(f"{engine} returned invalid JSON: {exc}") from exc


def svf_check(root: Path) -> dict[str, Any]:
    result = _run(
        [SVF_COMMAND, "--project", str(root), "--json", "check"],
        cwd=root,
        capture=True,
    )
    return _json_result(result, "svf check")


def svf_next(root: Path, *, yes: bool) -> dict[str, Any]:
    command = [SVF_COMMAND, "--project", str(root), "--json", "next"]
    if yes:
        command.append("--yes")
        result = _run(command, cwd=root, capture=True)
        return _json_result(result, "svf next")

    result = _run(command, cwd=root, capture=False)
    if result.returncode != 0:
        raise EngineError(f"svf next failed ({result.returncode})")
    return {}


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EngineError(f"cannot read pkgForge manifest {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise EngineError(f"pkgForge manifest must contain a JSON object: {path}")
    return data


def pkg_validate(manifest: Path) -> None:
    result = _run([PKGFORGE_COMMAND, "validate", str(manifest)], cwd=manifest.parent, capture=True)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no diagnostic output"
        raise EngineError(f"pkgforge validate failed ({result.returncode}): {detail}")


def enabled_backends(manifest: Path) -> list[str]:
    data = load_manifest(manifest)
    targets = data.get("TARGETS", {})
    if not isinstance(targets, dict):
        raise EngineError(f"invalid TARGETS section in {manifest}")

    supported = []
    for backend in ("DEBIAN", "ARCH"):
        config = targets.get(backend)
        if isinstance(config, dict) and config.get("ENABLED", False) is True:
            supported.append(backend.lower())
    return supported


def pkg_build(manifest: Path, backend: str, output: Path) -> str:
    command = [
        PKGFORGE_COMMAND,
        "build",
        str(manifest),
        "--backend",
        backend,
        "--output",
        str(output),
    ]
    result = _run(command, cwd=manifest.parent, capture=True)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no diagnostic output"
        raise EngineError(f"pkgforge build failed ({result.returncode}): {detail}")

    prefix = "Built and inspected package: "
    artifact_line = next(
        (line[len(prefix):].strip() for line in reversed(result.stdout.splitlines())
         if line.startswith(prefix)),
        None,
    )
    if not artifact_line:
        raise EngineError(
            "pkgforge build succeeded but did not report a package artifact path"
        )
    artifact = Path(artifact_line)
    if not artifact.is_absolute():
        artifact = manifest.parent / artifact
    artifact = artifact.resolve()
    if not artifact.is_file():
        raise EngineError(f"pkgforge reported an artifact that does not exist: {artifact}")
    return str(artifact)


def build_manifest(
    manifest: Path,
    *,
    backend: str | None = None,
    output: Path | None = None,
) -> list[dict[str, Any]]:
    pkg_validate(manifest)

    backends = [backend] if backend else enabled_backends(manifest)
    if not backends:
        raise EngineError(f"no supported enabled pkgForge build targets found in {manifest}")

    data = load_manifest(manifest)
    packaging = data.get("PACKAGING", {})
    configured_output = packaging.get("OUTPUT_DIRECTORY", "dist")
    base_output = (
        output.expanduser().resolve()
        if output is not None
        else manifest.parent / str(configured_output)
    )
    results = []

    for selected in backends:
        selected = selected.lower()
        if selected not in {"debian", "arch"}:
            raise EngineError(f"unsupported ProForge build backend: {selected}")
        target_output = base_output if len(backends) == 1 else base_output / selected
        target_output.mkdir(parents=True, exist_ok=True)
        artifact = pkg_build(manifest, selected, target_output)
        results.append(
            {
                "manifest": str(manifest),
                "backend": selected,
                "output": str(target_output),
                "result": artifact,
            }
        )
    return results


def build_project(
    project: dict[str, Any],
    *,
    manifest: str | None = None,
    backend: str | None = None,
    output: Path | None = None,
) -> list[dict[str, Any]]:
    root = Path(project["path"])
    manifests = project.get("manifests", [])
    selected = [manifest] if manifest else manifests
    if not selected:
        raise EngineError(f"project has no registered pkgForge manifests: {project['name']}")

    results: list[dict[str, Any]] = []
    for relative in selected:
        manifest_path = Path(relative)
        if not manifest_path.is_absolute():
            manifest_path = root / manifest_path
        if not manifest_path.is_file():
            raise EngineError(f"pkgForge manifest does not exist: {manifest_path}")
        results.extend(
            build_manifest(
                manifest_path,
                backend=backend,
                output=output,
            )
        )
    return results
