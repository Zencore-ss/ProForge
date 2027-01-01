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


def test_svf_next_reads_json_after_write_plan(tmp_path, monkeypatch):
    def run(command, *, cwd, capture):
        assert capture and "--yes" in command
        return engine.subprocess.CompletedProcess(
            command, 0, 'SVF will update the project.\nSVF will update targets.\n{"next":"1.2.3"}'
        )

    monkeypatch.setattr(engine, "_run", run)
    assert engine.svf_next(tmp_path, yes=True) == {"next": "1.2.3"}


@pytest.mark.parametrize("code,output", [(0, "invalid"), (1, "{}"), (0, "[]")])
def test_svf_failure_is_not_a_success(code, output):
    result = engine.subprocess.CompletedProcess([], code, output, "failed")
    with pytest.raises(EngineError):
        engine._json_result(result, "svf next")


def test_update_checks_all_versions_before_building(tmp_path, monkeypatch):
    (tmp_path / "pkgforge.toml").write_text('[PROJECT]\nVERSION = "1.1.0"')
    (tmp_path / "old.pkgforge.json").write_text('{"PROJECT":{"VERSION":"1.0.0"}}')
    project = {"path": tmp_path, "manifests": ["pkgforge.toml", "old.pkgforge.json"]}
    monkeypatch.setattr(engine, "build_manifest", lambda *a, **kw: pytest.fail("stale build"))
    with pytest.raises(EngineError, match="old.pkgforge.json"):
        engine.build_project(project, expected_version="1.1.0")
