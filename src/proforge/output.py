"""Human-readable CLI reports."""

import os
import sys


def _mark(symbol: str, color: int) -> str:
    if sys.stdout.isatty() and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb":
        return f"\033[{color}m{symbol}\033[0m"
    return symbol


def _details(project: dict) -> list[str]:
    lines = [f"  {project['path']}"]
    for key in ("master_config", "svf_config"):
        if project.get(key):
            lines.append(f"  {project[key]}")
    return lines


def _status(project: dict, verbose: bool) -> list[str]:
    name = project["name"]
    details = _details(project) if verbose else []
    if "error" in project:
        return [f"{_mark('✗', 31)} {name}", *details, f"  {project['error']}"]

    svf = project.get("svf") or {}
    canonical = svf.get("canonical") or {}
    version = canonical.get("version") or ""
    discovery = svf.get("discovery") or {}
    checks = svf.get("synchronization", [])
    errors = [*svf.get("errors", []), *discovery.get("errors", [])]
    failed = any(item.get("status") != "matching" for item in checks)
    if project.get("svf") is None:
        state = "Not configured"
    elif errors or canonical.get("status") != "valid" or failed:
        state = "Check failed"
        failed = True
    else:
        state = "Synced" if checks else "No sync checks"

    lines = [*details, f"  SVF  {state}"]
    for item in checks:
        if verbose or item.get("status") != "matching":
            lines.append(f"    {item['file']}  {item.get('status', 'unknown')}")
    lines.extend(f"    {error}" for error in errors)
    packages = project["pkgforge"]
    invalid = [item for item in packages if not item["valid"]]
    label = "None registered"
    if packages:
        label = f"{len(invalid)} invalid" if invalid else f"{len(packages)} valid"
    lines.append(f"  PKG  {label}")
    for item in packages:
        if verbose or not item["valid"]:
            lines.append(f"    {item['manifest']}  {item.get('error', 'valid')}")

    warnings = set()
    for item in discovery.get("unconfigured", []):
        warnings.add(f"SVF target missing  {item['file']}")
    for item in discovery.get("files", []):
        path = item["file"]
        if path.endswith(("pkgforge.json", "pkgforge.toml")) and path not in project["manifests"]:
            warnings.add(f"Unregistered  {path}")
    lines.extend(f"  {message}" for message in sorted(warnings))
    if failed or invalid:
        mark = _mark("✗", 31)
    elif warnings:
        mark = _mark("⚠", 33)
    else:
        mark = _mark("✓", 32)
    return [f"{mark} {name}  {version}".rstrip(), *lines]


def render(command: str, data: dict, *, verbose: bool = False) -> str:
    lines = []
    if command == "list":
        lines.append(f"Registered projects ({len(data['projects'])})")
        for project in data["projects"]:
            lines.append(f"  {project['name']}")
            if verbose:
                lines.extend(_details(project))
                lines.extend(f"  {path}" for path in project["manifests"])
    elif command == "status":
        projects = data.get("projects", [data])
        if "projects" in data:
            lines.append(f"ProForge ({len(projects)})")
        for project in projects:
            if lines:
                lines.append("")
            lines.extend(_status(project, verbose))
    elif command == "doctor":
        for key in ("svf", "pkgforge"):
            found = data[key]
            mark = _mark("✓", 32) if found else _mark("✗", 31)
            lines.append(
                f"{mark} {key}  {found if verbose and found else 'found' if found else 'missing'}"
            )
    elif command == "init":
        lines.append(f"Created {data['created']}")
        if verbose:
            lines.extend(f"  {key}  {value}" for key, value in data["project"].items())
    elif command in ("register", "remove"):
        action = "registered" if command == "register" else "removed"
        project = data[action]
        lines.append(f"{action.title()} {project['name']}")
        if verbose:
            lines.extend(_details(project))
            lines.extend(f"  {path}" for path in project["manifests"])
    else:
        lines.append(data["project"])
        version = data.get("version", {})
        before = version.get("before", version.get("current"))
        after = version.get("after", version.get("next"))
        if after:
            change = f"{before} → {after}" if before and before != after else after
            if before == after:
                change += " (unchanged)"
            lines.append(f"  Version  {change}")
        elif "version" in data:
            lines.append("  SVF completed")
        info = version.get("svf", version)
        if verbose and info:
            lines.append(f"  Impact  {info.get('impact') or 'none'}")
            lines.append(f"  Commits  {info.get('commit_count', 'unknown')}")
        if "builds" in data and not data["builds"]:
            lines.append("  No packages built")
        for build in data.get("builds", []):
            lines.append(f"  Built {build['backend']}  {build['result'] or build['output']}")
            if verbose:
                lines.extend([f"    {build['manifest']}", f"    {build['output']}"])
    if verbose and "registry" in data:
        lines.append(f"Registry  {data['registry']}")
    return "\n".join(lines)
