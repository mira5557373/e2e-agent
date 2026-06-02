from pathlib import Path


def test_workflows_readme_exists():
    """Verify .github/workflows/README.md exists."""
    readme_file = Path(".github/workflows/README.md")
    assert readme_file.exists(), "Workflows README should exist"


def test_workflows_readme_has_content():
    """Verify README has meaningful content about running locally vs CI."""
    readme_file = Path(".github/workflows/README.md")
    content = readme_file.read_text()

    assert len(content) > 100, "README should have substantive content"
    assert "pytest" in content.lower(), "Should mention pytest commands"
    assert "ruff" in content.lower(), "Should mention ruff linting"
    assert "local" in content.lower(), "Should explain local execution"
    assert "ci" in content.lower(), "Should mention CI execution"
    # Verify README documents key sections
    assert "## " in content, "README should have section headers"
    assert "```" in content, "README should have code examples"
