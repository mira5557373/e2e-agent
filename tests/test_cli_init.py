"""Tests for the init CLI command."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from e2e_agent.cli.exit_codes import SUCCESS
from e2e_agent.cli.init_cmd import cmd_init


@pytest.fixture
def bare_project(tmp_path: Path) -> Path:
    (tmp_path / "package.json").write_text('{"name":"test-app","dependencies":{}}')
    return tmp_path


class TestCmdInitScaffolding:
    async def test_creates_e2e_agent_dir(self, bare_project: Path):
        code = await cmd_init(project_root=bare_project, yes=True)
        assert code == SUCCESS
        assert (bare_project / ".e2e-agent").is_dir()

    async def test_creates_config_yaml(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        cfg_path = bare_project / ".e2e-agent" / "config.yaml"
        assert cfg_path.exists()
        data = yaml.safe_load(cfg_path.read_text())
        assert data["version"] == 1
        assert "base_url" in data
        assert "viewports" in data

    async def test_creates_gitignore(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        gi = bare_project / ".e2e-agent" / ".gitignore"
        assert gi.exists()
        content = gi.read_text()
        assert "auth_state/" in content
        assert "secrets/" in content
        assert "jobs/" in content
        assert ".env.e2e" in content

    async def test_gitignore_does_not_ignore_committed_knowledge(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        gi = bare_project / ".e2e-agent" / ".gitignore"
        content = gi.read_text()
        assert "!code_summary" in content or "code_summary" not in content

    async def test_skips_if_config_exists(self, bare_project: Path, capsys):
        (bare_project / ".e2e-agent").mkdir()
        (bare_project / ".e2e-agent" / "config.yaml").write_text("version: 1\n")
        code = await cmd_init(project_root=bare_project, yes=True)
        assert code == SUCCESS
        captured = capsys.readouterr()
        assert "already" in captured.out.lower()

    async def test_config_is_valid_yaml(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        cfg_path = bare_project / ".e2e-agent" / "config.yaml"
        data = yaml.safe_load(cfg_path.read_text())
        assert isinstance(data, dict)
        assert data["selector_strategy"] == "role_text_then_testid"

    async def test_idempotent_gitignore(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        gi_content_1 = (bare_project / ".e2e-agent" / ".gitignore").read_text()
        (bare_project / ".e2e-agent" / "config.yaml").unlink()
        await cmd_init(project_root=bare_project, yes=True)
        gi_content_2 = (bare_project / ".e2e-agent" / ".gitignore").read_text()
        assert gi_content_1 == gi_content_2
