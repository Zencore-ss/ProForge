import tomllib
from pathlib import Path

import pytest

from proforge.cli import main
from proforge.errors import ProForgeError
from proforge.master import (
    MASTER_CONFIG_NAME,
    derive_master_config,
    write_master_config,
)

PYPROJECT = """\
[project]
name = "demo-app"
description = "Demo application"
license = "MIT"
authors = [{ name = "Ada Lovelace", email = "ada@example.com" }]

[project.urls]
Homepage = "https://example.com/demo"
"""


def test_derive_master_config_from_pyproject(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    metadata = derive_master_config(tmp_path)
    assert metadata["name"] == "demo-app"
    assert metadata["description"] == "Demo application"
    assert metadata["license"] == "MIT"
    assert metadata["maintainer"] == "Ada Lovelace <ada@example.com>"
    assert metadata["homepage"] == "https://example.com/demo"


def test_derive_master_config_fallback_defaults(tmp_path: Path) -> None:
    metadata = derive_master_config(tmp_path)
    assert metadata["name"] == tmp_path.name
    assert metadata["license"] == "unknown"


def test_write_master_config_refuses_to_overwrite(tmp_path: Path) -> None:
    target = tmp_path / MASTER_CONFIG_NAME
    target.write_text("[project]\n", encoding="utf-8")
    with pytest.raises(ProForgeError, match="refusing to overwrite"):
        write_master_config(tmp_path)
    assert target.read_text(encoding="utf-8") == "[project]\n"


def test_cli_init_generates_master_config(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    assert main(["init", str(tmp_path)]) == 0
    data = tomllib.loads((tmp_path / MASTER_CONFIG_NAME).read_text(encoding="utf-8"))
    assert data["project"]["name"] == "demo-app"
