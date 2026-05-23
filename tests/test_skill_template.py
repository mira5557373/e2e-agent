"""Tests for e2e_agent.skill.template — SKILL.md template content."""

from e2e_agent.skill.template import SKILL_MD_TEMPLATE


class TestSkillMdTemplate:
    """SKILL_MD_TEMPLATE contains all required sections per spec §8.1."""

    def test_is_non_empty(self):
        assert len(SKILL_MD_TEMPLATE.strip()) > 100

    def test_has_yaml_frontmatter(self):
        assert SKILL_MD_TEMPLATE.startswith("---\n")
        assert "\nname: e2e-agent\n" in SKILL_MD_TEMPLATE

    def test_has_description_in_frontmatter(self):
        assert "description:" in SKILL_MD_TEMPLATE.split("---")[1]

    def test_mentions_when_to_invoke(self):
        lower = SKILL_MD_TEMPLATE.lower()
        assert "when to invoke" in lower or "when to use" in lower

    def test_has_prerequisites(self):
        assert "## Prerequisites" in SKILL_MD_TEMPLATE

    def test_has_run_command(self):
        assert "e2e-agent run" in SKILL_MD_TEMPLATE

    def test_has_json_events_flag(self):
        assert "--json-events" in SKILL_MD_TEMPLATE

    def test_lists_visible_event_types(self):
        assert "FlowDiscovered" in SKILL_MD_TEMPLATE
        assert "FlowCompleted" in SKILL_MD_TEMPLATE
        assert "JobCompleted" in SKILL_MD_TEMPLATE
        assert "FailureClassified" in SKILL_MD_TEMPLATE

    def test_has_confirmation_handling(self):
        assert "ConfirmationRequired" in SKILL_MD_TEMPLATE

    def test_has_exit_codes(self):
        assert "Exit code" in SKILL_MD_TEMPLATE or "exit code" in SKILL_MD_TEMPLATE

    def test_mentions_install_command(self):
        assert "pipx install e2e-agent" in SKILL_MD_TEMPLATE

    def test_mentions_init_command(self):
        assert "e2e-agent init" in SKILL_MD_TEMPLATE

    def test_mentions_doctor_for_config_errors(self):
        assert "e2e-agent doctor" in SKILL_MD_TEMPLATE

    def test_has_credentials_section(self):
        assert ".env.e2e" in SKILL_MD_TEMPLATE

    def test_has_lock_file_mention(self):
        lower = SKILL_MD_TEMPLATE.lower()
        assert "lock" in lower
        assert "another job" in lower or "already running" in lower

    def test_has_version_check(self):
        assert "e2e-agent --version" in SKILL_MD_TEMPLATE
