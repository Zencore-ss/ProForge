import pytest

from proforge import engine
from proforge.errors import EngineError


def test_build_uses_toml_target_and_output(tmp_path, monkeypatch):
    path = tmp_path / "pkgforge.toml"
    path.write_text(
        '[TARGETS.DEBIAN]\nENABLED = true\n[TARGETS.ARCH]\nENABLED = false\n'
        '[PACKAGING]\nOUTPUT_DIRECTORY = "packages"\n'
    )
    monkeypatch.setattr(engine, "pkg_validate", lambda path: None)
    monkeypatch.setattr(engine, "pkg_build", lambda *args: "ok")
    builds = engine.build_manifest(path)
    assert [b["backend"] for b in builds] == ["debian"]
    assert builds[0]["output"] == str(tmp_path / "packages")


def test_invalid_toml_reports_path(tmp_path):
    path = tmp_path / "pkgforge.toml"
    path.write_text("[")
    with pytest.raises(EngineError, match="pkgforge.toml"):
        engine.load_manifest(path)
