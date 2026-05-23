"""Tests for repair target loading and FlowSpec construction."""

import os

from e2e_agent.coordinator.repair import (
    build_repair_flow,
    load_repair_targets,
    read_spec_content,
)


def test_load_repair_targets_single_file(tmp_path):
    spec = tmp_path / "tests" / "login" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("test content", encoding="utf-8")
    targets = load_repair_targets([str(spec)], str(tmp_path))
    assert len(targets) == 1
    assert targets[0] == str(spec)


def test_load_repair_targets_glob(tmp_path):
    d = tmp_path / "tests" / "e2e"
    d.mkdir(parents=True)
    (d / "login.spec.ts").write_text("a", encoding="utf-8")
    (d / "signup.spec.ts").write_text("b", encoding="utf-8")
    (d / "not-a-spec.ts").write_text("c", encoding="utf-8")
    targets = load_repair_targets([str(d / "*.spec.ts")], str(tmp_path))
    assert len(targets) == 2
    basenames = sorted(os.path.basename(t) for t in targets)
    assert basenames == ["login.spec.ts", "signup.spec.ts"]


def test_load_repair_targets_multiple_paths(tmp_path):
    d = tmp_path / "tests"
    d.mkdir()
    f1 = d / "a.spec.ts"
    f2 = d / "b.spec.ts"
    f1.write_text("a", encoding="utf-8")
    f2.write_text("b", encoding="utf-8")
    targets = load_repair_targets([str(f1), str(f2)], str(tmp_path))
    assert len(targets) == 2


def test_load_repair_targets_deduplicates(tmp_path):
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("content", encoding="utf-8")
    targets = load_repair_targets([str(spec), str(spec)], str(tmp_path))
    assert len(targets) == 1


def test_load_repair_targets_missing_file(tmp_path):
    targets = load_repair_targets([str(tmp_path / "nonexistent.spec.ts")], str(tmp_path))
    assert len(targets) == 0


def test_load_repair_targets_empty():
    targets = load_repair_targets([], "/tmp")
    assert targets == []


def test_load_repair_targets_outside_project_root(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    spec = outside / "evil.spec.ts"
    spec.write_text("test content", encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir()
    targets = load_repair_targets([str(spec)], str(project))
    assert len(targets) == 0


def test_read_spec_content(tmp_path):
    spec = tmp_path / "test.spec.ts"
    spec.write_text("import { test } from '@playwright/test';", encoding="utf-8")
    content = read_spec_content(str(spec))
    assert content == "import { test } from '@playwright/test';"


def test_read_spec_content_missing_file():
    content = read_spec_content("/nonexistent/path.spec.ts")
    assert content is None


def test_build_repair_flow_from_path():
    flow = build_repair_flow(
        spec_path="tests/e2e/login/login.spec.ts",
        base_url="http://localhost:3000",
    )
    assert flow.id != ""
    assert flow.title == "repair: login.spec.ts"
    assert flow.start_url == "http://localhost:3000"
    assert flow.priority == "p0"
    assert "login" in flow.related_files[0]


def test_build_repair_flow_custom_base_url():
    flow = build_repair_flow(
        spec_path="tests/checkout/checkout.spec.ts",
        base_url="https://staging.example.com",
    )
    assert flow.start_url == "https://staging.example.com"


def test_build_repair_flow_sets_tags():
    flow = build_repair_flow(
        spec_path="tests/e2e/login/login.spec.ts",
        base_url="http://localhost:3000",
    )
    assert "repair" in flow.tags
