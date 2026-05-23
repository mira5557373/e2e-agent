"""Tests for the init CLI command."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import yaml

from e2e_agent.cli.exit_codes import SUCCESS
from e2e_agent.cli.init_cmd import cmd_init, detect_playwright, scaffold_playwright_config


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


class TestDetectPlaywright:
    def test_detects_playwright_in_dev_deps(self, tmp_path: Path):
        (tmp_path / "package.json").write_text(
            json.dumps({"devDependencies": {"@playwright/test": "^1.42.0"}})
        )
        assert detect_playwright(tmp_path) is True

    def test_detects_playwright_in_deps(self, tmp_path: Path):
        (tmp_path / "package.json").write_text(
            json.dumps({"dependencies": {"@playwright/test": "^1.42.0"}})
        )
        assert detect_playwright(tmp_path) is True

    def test_returns_false_when_missing(self, tmp_path: Path):
        (tmp_path / "package.json").write_text(json.dumps({"dependencies": {"react": "^18.0.0"}}))
        assert detect_playwright(tmp_path) is False

    def test_returns_false_when_no_package_json(self, tmp_path: Path):
        assert detect_playwright(tmp_path) is False


class TestScaffoldPlaywrightConfig:
    def test_creates_config_file(self, tmp_path: Path):
        scaffold_playwright_config(tmp_path, base_url="http://localhost:3000")
        cfg = tmp_path / "playwright.config.ts"
        assert cfg.exists()
        content = cfg.read_text()
        assert "defineConfig" in content
        assert "http://localhost:3000" in content

    def test_skips_if_exists(self, tmp_path: Path):
        existing = "existing config"
        (tmp_path / "playwright.config.ts").write_text(existing)
        scaffold_playwright_config(tmp_path, base_url="http://localhost:3000")
        assert (tmp_path / "playwright.config.ts").read_text() == existing

    def test_respects_custom_base_url(self, tmp_path: Path):
        scaffold_playwright_config(tmp_path, base_url="http://localhost:5173")
        content = (tmp_path / "playwright.config.ts").read_text()
        assert "http://localhost:5173" in content


class TestRootGitignore:
    async def test_init_adds_env_e2e_to_root_gitignore(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        gi = bare_project / ".gitignore"
        assert gi.exists()
        content = gi.read_text(encoding="utf-8")
        assert ".env.e2e" in content

    async def test_init_preserves_existing_root_gitignore(self, bare_project: Path):
        gi = bare_project / ".gitignore"
        gi.write_text("node_modules/\n.next/\n", encoding="utf-8")
        await cmd_init(project_root=bare_project, yes=True)
        content = gi.read_text(encoding="utf-8")
        assert "node_modules/" in content
        assert ".env.e2e" in content

    async def test_init_does_not_duplicate_env_e2e(self, bare_project: Path):
        gi = bare_project / ".gitignore"
        gi.write_text(".env.e2e\n", encoding="utf-8")
        await cmd_init(project_root=bare_project, yes=True)
        content = gi.read_text(encoding="utf-8")
        assert content.count(".env.e2e") == 1

    async def test_init_adds_gitignore_on_reinit(self, bare_project: Path):
        """Already-initialized projects must also get root .gitignore update."""
        await cmd_init(project_root=bare_project, yes=True)
        gi = bare_project / ".gitignore"
        if gi.exists():
            gi.unlink()
        # Re-init hits early-return path (config exists)
        await cmd_init(project_root=bare_project, yes=True)
        assert gi.exists()
        assert ".env.e2e" in gi.read_text(encoding="utf-8")


class TestReinitPlaywrightConfig:
    async def test_reinit_creates_missing_playwright_config(self, bare_project: Path):
        """Re-init path should scaffold playwright.config.ts if missing."""
        await cmd_init(project_root=bare_project, yes=True)
        (bare_project / "playwright.config.ts").unlink()
        assert not (bare_project / "playwright.config.ts").exists()
        await cmd_init(project_root=bare_project, yes=True)
        assert (bare_project / "playwright.config.ts").exists()

    async def test_reinit_preserves_existing_playwright_config(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        (bare_project / "playwright.config.ts").write_text("custom config")
        await cmd_init(project_root=bare_project, yes=True)
        assert (bare_project / "playwright.config.ts").read_text() == "custom config"


class TestCmdInitPlaywright:
    async def test_scaffolds_playwright_config(self, bare_project: Path):
        await cmd_init(project_root=bare_project, yes=True)
        assert (bare_project / "playwright.config.ts").exists()

    async def test_does_not_overwrite_existing_pw_config(self, bare_project: Path):
        (bare_project / "playwright.config.ts").write_text("custom")
        await cmd_init(project_root=bare_project, yes=True)
        assert (bare_project / "playwright.config.ts").read_text() == "custom"

    async def test_install_playwright_with_yes(self, bare_project: Path):
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"", b"")
        mock_proc.returncode = 0
        with patch("asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            await cmd_init(project_root=bare_project, yes=True)
        npm_calls = [
            c for c in mock_exec.call_args_list if any("install" in str(a) for a in c.args)
        ]
        assert len(npm_calls) > 0

    async def test_skip_install_when_playwright_present(self, bare_project: Path):
        (bare_project / "package.json").write_text(
            json.dumps({"devDependencies": {"@playwright/test": "^1.42.0"}})
        )
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"", b"")
        mock_proc.returncode = 0
        with patch("asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            await cmd_init(project_root=bare_project, yes=True)
        npm_calls = [
            c for c in mock_exec.call_args_list if any("install" in str(a) for a in c.args)
        ]
        assert len(npm_calls) == 0
