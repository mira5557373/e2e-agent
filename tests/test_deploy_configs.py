"""Validate Dockerfile, docker-compose.yml, and Helm chart structure."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestDockerfile:
    def test_exists(self):
        assert (REPO_ROOT / "Dockerfile").is_file()

    def test_has_from_instruction(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "FROM" in content

    def test_exposes_port_8000(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "EXPOSE 8000" in content

    def test_has_cmd_or_entrypoint(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "CMD" in content or "ENTRYPOINT" in content

    def test_installs_web_extras(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "[web]" in content

    def test_multi_stage_build(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert content.count("FROM") >= 2


class TestDockerfileSandbox:
    def test_exists(self):
        assert (REPO_ROOT / "Dockerfile.sandbox").is_file()

    def test_based_on_node(self):
        content = (REPO_ROOT / "Dockerfile.sandbox").read_text()
        assert "node" in content.lower()

    def test_installs_playwright(self):
        content = (REPO_ROOT / "Dockerfile.sandbox").read_text()
        assert "playwright" in content.lower()

    def test_installs_e2e_agent(self):
        content = (REPO_ROOT / "Dockerfile.sandbox").read_text()
        assert "e2e-agent" in content or "pip install" in content
