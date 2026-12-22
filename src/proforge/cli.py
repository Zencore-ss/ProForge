"""ProForge command-line interface."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__
from .engine import (
    PKGFORGE_COMMAND,
    SVF_COMMAND,
    build_project,
    pkg_validate,
    svf_check,
    svf_next,
)
from .errors import ProForgeError
from .master import derive_master_config, write_master_config
from .release import release_project
from .registry import (
    default_registry_path,
    get_project,
    load_registry,
    register_project,
    remove_project,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="proforge",
        description="Project-level orchestration for SemVer Forge and pkgForge.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument("--verbose", action="store_true", help="show expanded operation details")
    parser.add_argument("--debug", action="store_true", help="show diagnostic details")
    parser.add_argument(
        "--registry",
        type=Path,
        help="use a specific project registry instead of the default local registry",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser(
        "init", help="generate the .forge.toml master config for a project"
    )
    init.add_argument("path", type=Path, nargs="?", default=Path("."))

    register = sub.add_parser("register", help="add or refresh a project in the ProForge registry")
    register.add_argument("path", type=Path, nargs="?", default=Path("."))
    register.add_argument("--name", help="override the discovered project name")

    sub.add_parser("list", help="list registered projects")

    remove = sub.add_parser("remove", help="remove a project from the registry")
    remove.add_argument("project")

    status = sub.add_parser("status", help="inspect one project or all registered projects")
    status.add_argument("project", nargs="?")

    version = sub.add_parser("version", aliases=["up"], help="run SemVer Forge version advancement")
    version.add_argument("project")
    version.add_argument("--yes", action="store_true", help="authorize writes without prompting")

    build = sub.add_parser("build", help="build packages for a registered project")
    build.add_argument("project")
    build.add_argument("--manifest", help="build one registered manifest")
    build.add_argument("--backend", choices=("debian", "arch"))
    build.add_argument("--output", type=Path)

    update = sub.add_parser(
        "update",
        help="advance the project version, then build packages when the version changed",
    )
    update.add_argument("project")
    update.add_argument("--yes", action="store_true", help="authorize SemVer Forge writes")
    update.add_argument("--no-build", action="store_true", help="advance the version without building")
    update.add_argument("--manifest", help="build one registered manifest")
    update.add_argument("--backend", choices=("debian", "arch"))
    update.add_argument("--output", type=Path)

    release = sub.add_parser(
        "release",
        help="build package artifacts, tag the version, push it, and publish a GitHub Release",
    )
    release.add_argument("project")
    release.add_argument("--manifest", help="release one registered manifest")
    release.add_argument("--backend", choices=("debian", "arch"))
    release.add_argument("--output", type=Path)
    release.add_argument("--yes", action="store_true", help="authorize the release without prompting")

    sub.add_parser("doctor", help="verify that the forge engines are executable")
    return parser


def _emit(data: object, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, sort_keys=True, default=str))
    elif isinstance(data, str):
        print(data)
    else:
        print(json.dumps(data, indent=2, sort_keys=True, default=str))


def _require_svf(project: dict) -> None:
    if not project.get("svf_config"):
        raise ProForgeError(f"project is not managed by SemVer Forge: {project['name']}")


def _status_one(project: dict) -> dict:
    root = Path(project["path"])
    result = {
        "name": project["name"],
        "path": str(root),
        "svf_config": project.get("svf_config"),
        "manifests": project.get("manifests", []),
        "svf": None,
        "pkgforge": [],
    }

    if project.get("svf_config"):
        result["svf"] = svf_check(root)

    for manifest in project.get("manifests", []):
        path = root / manifest
        try:
            pkg_validate(path)
            result["pkgforge"].append({"manifest": manifest, "valid": True})
        except ProForgeError as exc:
            result["pkgforge"].append({"manifest": manifest, "valid": False, "error": str(exc)})
    return result


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    registry = args.registry or default_registry_path()

    try:
        if args.command == "init":
            target = write_master_config(args.path)
            _emit(
                {"created": str(target), "project": derive_master_config(args.path)},
                args.json,
            )
            return 0

        if args.command == "register":
            info = register_project(args.path, name=args.name, registry_path=registry)
            _emit({"registered": info, "registry": str(registry)}, args.json)
            return 0

        if args.command == "list":
            data = load_registry(registry)
            _emit({"registry": str(registry), "projects": data["projects"]}, args.json)
            return 0

        if args.command == "remove":
            removed = remove_project(args.project, registry)
            _emit({"removed": removed, "registry": str(registry)}, args.json)
            return 0

        if args.command == "status":
            if args.project:
                project = get_project(args.project, registry)
                _emit(_status_one(project), args.json)
            else:
                data = load_registry(registry)
                results = []
                for project in data["projects"]:
                    try:
                        results.append(_status_one(project))
                    except ProForgeError as exc:
                        results.append(
                            {
                                "name": project.get("name"),
                                "path": project.get("path"),
                                "error": str(exc),
                            }
                        )
                _emit({"registry": str(registry), "projects": results}, args.json)
            return 0

        if args.command in {"version", "up"}:
            project = get_project(args.project, registry)
            _require_svf(project)
            result = svf_next(Path(project["path"]), yes=args.yes)
            _emit({"project": project["name"], "version": result}, args.json)
            return 0

        if args.command == "build":
            project = get_project(args.project, registry)
            result = build_project(
                project,
                manifest=args.manifest,
                backend=args.backend,
                output=args.output,
            )
            _emit({"project": project["name"], "builds": result}, args.json)
            return 0

        if args.command == "release":
            project = get_project(args.project, registry)
            result = release_project(
                project,
                manifest=args.manifest,
                backend=args.backend,
                output=args.output,
                yes=args.yes,
            )
            _emit(result, args.json)
            return 0

        if args.command == "update":
            project = get_project(args.project, registry)
            _require_svf(project)
            root = Path(project["path"])
            before = svf_check(root)
            version_result = svf_next(root, yes=args.yes)
            after = svf_check(root)

            before_version = (before or {}).get("canonical", {}).get("version")
            after_version = (after or {}).get("canonical", {}).get("version")
            changed = before_version != after_version

            builds = []
            if changed and not args.no_build and project.get("manifests"):
                builds = build_project(
                    project,
                    manifest=args.manifest,
                    backend=args.backend,
                    output=args.output,
                )

            _emit(
                {
                    "project": project["name"],
                    "version": {
                        "before": before_version,
                        "after": after_version,
                        "changed": changed,
                        "svf": version_result,
                    },
                    "builds": builds,
                },
                args.json,
            )
            return 0

        if args.command == "doctor":
            report = {
                "svf": shutil.which(SVF_COMMAND),
                "pkgforge": shutil.which(PKGFORGE_COMMAND),
                "registry": str(registry),
            }
            _emit(report, args.json)
            return 0 if report["svf"] and report["pkgforge"] else 1

        _parser().error("unhandled command")
    except ProForgeError as exc:
        print(f"proforge: error: {exc}", file=sys.stderr)
        if args.debug:
            import traceback
            traceback.print_exc()
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"proforge: error: {exc}", file=sys.stderr)
        if args.debug:
            import traceback
            traceback.print_exc()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
