"""Tests for SKILL.md scaffolding during e2e-agent init."""

from pathlib import Path

import pytest

from e2e_agent.cli.init_cmd import cmd_init
from e2e_agent.skill.template import SKILL_MD_TEMPLATE


@pytest.fixture
def project_with_playwright(tmp_path: Path) -> Path:
    """A minimal project where Playwright is already installed."""
    (tmp_path / "package.json").write_text(
        '{"name":"test","devDependencies":{"@playwright/test":"1.40.0"}}'
    )
    (tmp_path / "playwright.config.ts").write_text("export default {}")
    return tmp_path


class TestInitSkillScaffolding:
    """cmd_init scaffolds .claude/skills/e2e-agent/SKILL.md."""

    async def test_init_creates_skill_md(self, project_with_playwright):
        await cmd_init(project_root=project_with_playwright, yes=True)
        skill_path = project_with_playwright / ".claude" / "skills" / "e2e-agent" / "SKILL.md"
        assert skill_path.exists()
        assert skill_path.read_text(encoding="utf-8") == SKILL_MD_TEMPLATE

    async def test_does_not_overwrite_existing_skill(self, project_with_playwright):
        skill_dir = project_with_playwright / ".claude" / "skills" / "e2e-agent"
        skill_dir.mkdir(parents=True)
        custom = "# Custom skill content"
        (skill_dir / "SKILL.md").write_text(custom, encoding="utf-8")
        await cmd_init(project_root=project_with_playwright, yes=True)
        assert (skill_dir / "SKILL.md").read_text(encoding="utf-8") == custom

    async def test_reinit_scaffolds_skill_if_missing(self, project_with_playwright):
        await cmd_init(project_root=project_with_playwright, yes=True)
        skill_path = project_with_playwright / ".claude" / "skills" / "e2e-agent" / "SKILL.md"
        assert skill_path.exists()
        skill_path.unlink()
        await cmd_init(project_root=project_with_playwright, yes=True)
        assert skill_path.exists()
        assert skill_path.read_text(encoding="utf-8") == SKILL_MD_TEMPLATE
