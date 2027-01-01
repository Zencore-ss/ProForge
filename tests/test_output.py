import json

import pytest

from proforge import cli, engine
from proforge.output import render


def test_modes(tmp_path, capsys, monkeypatch):
    args = ["--registry", str(tmp_path / "registry.toml")]
    assert cli.main([*args, "register", str(tmp_path), "--name", "demo"]) == 0
    assert capsys.readouterr().out == "Registered demo\n"
    assert cli.main([*args, "list"]) == 0
    assert capsys.readouterr().out == "Registered projects (1)\n  demo\n"
    assert cli.main([*args, "--verbose", "list"]) == 0
    assert str(tmp_path) in capsys.readouterr().out
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm")
    assert cli.main([*args, "status", "demo"]) == 0
    assert "\033[32m" in capsys.readouterr().out
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli.main([*args, "status"]) == 0
    assert "\033" not in capsys.readouterr().out
    assert cli.main([*args, "--json", "--debug", "--verbose", "status"]) == 0
    output = capsys.readouterr()
    assert json.loads(output.out)["projects"][0]["svf"] is None
    assert "registry=" in output.err
    assert cli.main([*args, "remove", "demo"]) == 0
    assert capsys.readouterr().out == "Removed demo\n"


def test_status_issues_and_width():
    item = {"file": "pkgforge.toml"}
    report = {
        "name": "showMeEverything",
        "path": "/demo",
        "manifests": [],
        "svf": {
            "canonical": {"version": "1.2.3", "status": "valid"},
            "configuration": {"effective": {}},
            "discovery": {"files": [item], "unconfigured": [item]},
            "synchronization": [{"file": "VERSION", "status": "matching"}],
        },
        "pkgforge": [],
    }
    text = render("status", report)
    assert "⚠ showMeEverything  1.2.3" in text
    assert "Unregistered" in text and "SVF target missing" in text
    assert "configuration" not in text and "VERSION" not in text
    assert max(map(len, text.splitlines())) <= 40
    assert "VERSION" in render("status", report, verbose=True)
    report["svf"]["synchronization"][0]["status"] = "mismatch"
    report["pkgforge"].append({"manifest": "bad", "valid": False, "error": "broken"})
    text = render("status", report)
    assert "✗" in text and "mismatch" in text and "broken" in text
    assert "offline" in render("status", {"name": "demo", "error": "offline"})


@pytest.mark.parametrize("cmd", ["up", "version", "update"])
def test_version(cmd):
    version = {"current": "1", "next": "2"}
    if cmd == "update":
        version = {"before": "1", "after": "2", "svf": version}
    assert "1 → 2" in render(cmd, {"project": "demo", "version": version})


def test_build_and_doctor():
    build = {"backend": "arch", "result": "demo.pkg", "output": "dist", "manifest": "pkgforge.toml"}
    assert "demo.pkg" in render("build", {"project": "demo", "builds": [build]})
    assert "missing" in render("doctor", {"svf": None, "pkgforge": "/bin/pkgforge"})


def test_interactive_svf_does_not_dump_json(tmp_path, monkeypatch):
    def run(command, *, cwd, capture):
        assert not capture and "--json" not in command and "--yes" not in command
        return engine.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(engine, "_run", run)
    assert engine.svf_next(tmp_path, yes=False) == {}
