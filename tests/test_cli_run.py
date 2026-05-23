"""Tests for the run CLI command."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from e2e_agent.cli.run_cmd import build_coordinator_config, build_job_spec, load_project_config
from e2e_agent.config import default_config_dict


@pytest.fixture
def configured_project(tmp_path: Path) -> Path:
    (tmp_path / ".e2e-agent").mkdir()
    (tmp_path / ".e2e-agent" / "config.yaml").write_text(
        yaml.dump(default_config_dict()), encoding="utf-8"
    )
    (tmp_path / "tests").mkdir()
    return tmp_path


class TestLoadProjectConfig:
    def test_loads_valid_config(self, configured_project: Path):
        cfg = load_project_config(configured_project)
        assert cfg.version == 1
        assert cfg.base_url == "http://localhost:3000"

    def test_raises_config_error_when_missing(self, tmp_path: Path):
        from e2e_agent.exceptions import ConfigError

        with pytest.raises(ConfigError):
            load_project_config(tmp_path)


class TestBuildJobSpec:
    def test_default_job_spec(self):
        spec = build_job_spec(prompt=None, scope=[], mode="run")
        assert spec.mode == "run"
        assert spec.prompt is None
        assert spec.scope == []
        assert spec.target_paths == []
        assert len(spec.job_id) == 26

    def test_job_spec_with_prompt(self):
        spec = build_job_spec(prompt="test the login flow", scope=[], mode="run")
        assert spec.prompt == "test the login flow"

    def test_job_spec_with_scope(self):
        spec = build_job_spec(prompt=None, scope=["/login", "/dashboard"], mode="run")
        assert spec.scope == ["/login", "/dashboard"]

    def test_job_spec_explore_mode(self):
        spec = build_job_spec(prompt=None, scope=[], mode="explore")
        assert spec.mode == "explore"

    def test_job_ids_are_unique(self):
        s1 = build_job_spec(prompt=None, scope=[], mode="run")
        s2 = build_job_spec(prompt=None, scope=[], mode="run")
        assert s1.job_id != s2.job_id


class TestBuildCoordinatorConfig:
    def test_maps_project_config_fields(self, configured_project: Path):
        cfg = load_project_config(configured_project)
        coord_cfg = build_coordinator_config(cfg, configured_project)
        assert coord_cfg.base_url == "http://localhost:3000"
        assert coord_cfg.test_dir == "tests"
        assert coord_cfg.concurrency == 1
