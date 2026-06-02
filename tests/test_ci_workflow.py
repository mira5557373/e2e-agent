from pathlib import Path

import yaml


def test_github_workflow_exists():
    """Verify .github/workflows/test.yml exists."""
    workflow_file = Path(".github/workflows/test.yml")
    assert workflow_file.exists(), "Workflow file should exist"


def test_workflow_yaml_valid():
    """Verify workflow YAML is valid."""
    with open(".github/workflows/test.yml") as f:
        workflow = yaml.safe_load(f)
    assert isinstance(workflow, dict), "Workflow should be a valid YAML dict"
    assert "on" in workflow, "Workflow should have trigger configuration"
    assert "jobs" in workflow, "Workflow should have jobs"


def test_workflow_has_required_triggers():
    """Verify workflow triggers on push and pull_request."""
    with open(".github/workflows/test.yml") as f:
        workflow = yaml.safe_load(f)

    assert "on" in workflow, "Workflow should have 'on' trigger"
    triggers = workflow["on"]

    assert "push" in triggers, "Workflow should trigger on push"
    assert "branches" in triggers["push"], "Push should specify branches"
    assert "main" in triggers["push"]["branches"], "Push should include main branch"

    assert "pull_request" in triggers, "Workflow should trigger on pull_request"


def test_workflow_has_concurrency():
    """Verify workflow has concurrency group."""
    with open(".github/workflows/test.yml") as f:
        workflow = yaml.safe_load(f)

    assert "concurrency" in workflow, "Workflow should have concurrency"
    concurrency = workflow["concurrency"]

    assert "group" in concurrency, "Concurrency should have group"
    assert "cancel-in-progress" in concurrency, "Concurrency should have cancel-in-progress"
    assert concurrency["cancel-in-progress"] is True, "Should cancel in-progress runs"


def test_workflow_has_matrix():
    """Verify workflow has matrix for os and python versions."""
    with open(".github/workflows/test.yml") as f:
        workflow = yaml.safe_load(f)

    test_job = workflow["jobs"]["test"]
    strategy = test_job["strategy"]

    assert "matrix" in strategy, "Job should have matrix"
    matrix = strategy["matrix"]

    assert "os" in matrix, "Matrix should have os"
    assert "ubuntu-latest" in matrix["os"], "Should include ubuntu-latest"
    assert "windows-latest" in matrix["os"], "Should include windows-latest"

    assert "python-version" in matrix, "Matrix should have python-version"
    python_versions = matrix["python-version"]
    assert "3.11" in python_versions, "Should include Python 3.11"
    assert "3.12" in python_versions, "Should include Python 3.12"


def test_workflow_has_required_steps():
    """Verify workflow has pytest, ruff, and other critical steps."""
    with open(".github/workflows/test.yml") as f:
        workflow = yaml.safe_load(f)

    test_job = workflow["jobs"]["test"]
    steps = test_job["steps"]

    step_names = [step.get("name", "").lower() for step in steps]

    assert any("checkout" in name for name in step_names), "Should have checkout step"
    assert any("python" in name for name in step_names), "Should have setup python step"
    assert any("pytest" in name for name in step_names), "Should have pytest step"
    assert any("ruff" in name and "check" in name for name in step_names), (
        "Should have ruff check step"
    )
    assert any("ruff" in name and "format" in name for name in step_names), (
        "Should have ruff format step"
    )


def test_workflow_uses_pinned_actions():
    """Verify actions are pinned to specific versions, not @master."""
    with open(".github/workflows/test.yml") as f:
        workflow = yaml.safe_load(f)

    test_job = workflow["jobs"]["test"]
    steps = test_job["steps"]

    for step in steps:
        if "uses" in step:
            uses = step["uses"]
            assert "@master" not in uses, f"Action {uses} should not use @master"
            # Should have version pinned (e.g., @v4, @v5, sha, etc.)
            if "/" in uses:
                assert "@" in uses, f"Action {uses} should be pinned to a version"
