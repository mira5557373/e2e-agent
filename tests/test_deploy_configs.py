"""Validate Dockerfile, docker-compose.yml, and Helm chart structure."""

from __future__ import annotations

from pathlib import Path

import yaml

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


class TestDockerCompose:
    def test_exists(self):
        assert (REPO_ROOT / "docker-compose.yml").is_file()

    def test_valid_yaml(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        assert isinstance(parsed, dict)

    def test_has_required_services(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        services = set(parsed.get("services", {}).keys())
        assert {"api", "worker", "postgres", "redis", "init"}.issubset(services)

    def test_api_exposes_8000(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        api = parsed["services"]["api"]
        ports = [str(p) for p in api.get("ports", [])]
        assert any("8000" in p for p in ports)

    def test_api_depends_on_postgres_and_redis(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        api = parsed["services"]["api"]
        deps = api.get("depends_on", [])
        if isinstance(deps, dict):
            deps = list(deps.keys())
        assert "postgres" in deps
        assert "redis" in deps

    def test_api_uses_env_file(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        api = parsed["services"]["api"]
        assert api.get("env_file") == ".env"


class TestEnvExample:
    def test_exists(self):
        assert (REPO_ROOT / ".env.example").is_file()

    def test_has_required_vars(self):
        content = (REPO_ROOT / ".env.example").read_text()
        assert "DATABASE_URL" in content
        assert "SECRET_KEY" in content
        assert "REDIS_URL" in content

    def test_has_single_tenant_vars(self):
        content = (REPO_ROOT / ".env.example").read_text()
        assert "SINGLE_TENANT" in content
        assert "SINGLE_TENANT_TOKEN" in content


class TestHelmChart:
    def test_chart_yaml_exists(self):
        assert (REPO_ROOT / "deploy" / "helm" / "Chart.yaml").is_file()

    def test_chart_yaml_valid(self):
        content = (REPO_ROOT / "deploy" / "helm" / "Chart.yaml").read_text()
        parsed = yaml.safe_load(content)
        assert parsed["name"] == "e2e-agent"
        assert "version" in parsed
        assert "appVersion" in parsed

    def test_values_yaml_exists(self):
        assert (REPO_ROOT / "deploy" / "helm" / "values.yaml").is_file()

    def test_values_has_image_config(self):
        content = (REPO_ROOT / "deploy" / "helm" / "values.yaml").read_text()
        parsed = yaml.safe_load(content)
        assert "image" in parsed
        assert "repository" in parsed["image"]

    def test_templates_exist(self):
        templates = REPO_ROOT / "deploy" / "helm" / "templates"
        assert (templates / "deployment.yaml").is_file()
        assert (templates / "service.yaml").is_file()
        assert (templates / "configmap.yaml").is_file()
        assert (templates / "secrets.yaml").is_file()

    def test_deployment_template_references_image(self):
        content = (REPO_ROOT / "deploy" / "helm" / "templates" / "deployment.yaml").read_text()
        assert ".Values.image" in content
