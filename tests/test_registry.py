from pathlib import Path

from proforge.registry import (
    default_registry_path,
    discover_manifests,
    load_registry,
    register_project,
    remove_project,
)


def test_discover_manifests_skips_build_directories(tmp_path: Path) -> None:
    (tmp_path / "pkgforge.json").write_text("{}", encoding="utf-8")
    (tmp_path / "examples").mkdir()
    (tmp_path / "examples" / "demo.pkgforge.json").write_text("{}", encoding="utf-8")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "ignored.pkgforge.json").write_text("{}", encoding="utf-8")

    assert discover_manifests(tmp_path) == ["examples/demo.pkgforge.json", "pkgforge.json"]


def test_register_and_remove(tmp_path: Path) -> None:
    registry = tmp_path / "registry.toml"
    project = tmp_path / "demo"
    project.mkdir()
    (project / ".semver-forge.toml").write_text(
        '[project]\nname = "demo-project"\n',
        encoding="utf-8",
    )

    info = register_project(project, registry_path=registry)
    assert info["name"] == "demo-project"
    assert load_registry(registry)["projects"][0]["path"] == str(project.resolve())

    removed = remove_project("demo-project", registry)
    assert removed["name"] == "demo-project"
    assert load_registry(registry)["projects"] == []


def test_register_records_master_config_and_prefers_its_name(tmp_path: Path) -> None:
    registry = tmp_path / "registry.toml"
    project = tmp_path / "demo"
    project.mkdir()
    (project / ".semver-forge.toml").write_text(
        '[project]\nname = "svf-name"\n',
        encoding="utf-8",
    )
    (project / ".forge.toml").write_text(
        '[project]\nname = "master-name"\n',
        encoding="utf-8",
    )

    info = register_project(project, registry_path=registry)
    assert info["name"] == "master-name"
    assert info["master_config"] == ".forge.toml"
    saved = load_registry(registry)["projects"][0]
    assert saved["master_config"] == ".forge.toml"


def test_default_registry_path_honors_override(monkeypatch, tmp_path: Path) -> None:
    override = tmp_path / "custom.toml"
    monkeypatch.setenv("PROFORGE_REGISTRY", str(override))
    assert default_registry_path() == override


def test_register_discovers_toml_and_legacy_manifests(tmp_path):
    (tmp_path / "pkgforge.toml").touch()
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist/ignored.pkgforge.toml").touch()
    (tmp_path / "demo.pkgforge.toml").touch()
    (tmp_path / "legacy.pkgforge.json").touch()
    registry = tmp_path / "registry.toml"
    register_project(tmp_path, registry_path=registry)
    assert load_registry(registry)["projects"][0]["manifests"] == [
        "demo.pkgforge.toml", "legacy.pkgforge.json", "pkgforge.toml"
    ]
