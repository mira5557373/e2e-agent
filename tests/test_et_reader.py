"""Tests for test file reader (existing_tests.read) with PathPolicy enforcement."""

from pathlib import Path

import pytest

from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.existing_tests.reader import read_test_file
from e2e_agent.policies import PathPolicy


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_read_test_file(tmp_path):
    content = 'import { test } from "@playwright/test";\ntest("a", () => {});\n'
    _write(tmp_path / "tests" / "a.spec.ts", content)

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[],
        readable_paths=[tmp_path / "tests"],
    )
    result = read_test_file(tmp_path / "tests" / "a.spec.ts", path_policy=policy)
    assert result == content


def test_read_outside_readable_paths(tmp_path):
    _write(tmp_path / "secret" / "creds.ts", "secret")

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[],
        readable_paths=[tmp_path / "tests"],
    )
    with pytest.raises(PathPolicyViolation):
        read_test_file(tmp_path / "secret" / "creds.ts", path_policy=policy)


def test_read_nonexistent_file(tmp_path):
    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[],
        readable_paths=[tmp_path / "tests"],
    )
    with pytest.raises(FileNotFoundError):
        read_test_file(tmp_path / "tests" / "missing.spec.ts", path_policy=policy)


def test_read_utf8_content(tmp_path):
    content = 'test("unicode: éàü", () => {});\n'
    test_dir = tmp_path / "tests"
    _write(test_dir / "unicode.spec.ts", content)

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[test_dir],
        patchable_paths=[],
        readable_paths=[test_dir],
    )
    result = read_test_file(test_dir / "unicode.spec.ts", path_policy=policy)
    assert "é" in result
