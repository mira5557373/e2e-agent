"""Tests for test file scanning (existing_tests.list)."""

from pathlib import Path

from e2e_agent.existing_tests.scanner import list_test_files
from e2e_agent.existing_tests.types import TestFileInfo


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_list_spec_ts_files(tmp_path):
    _write(tmp_path / "login.spec.ts", 'test("login", () => {});')
    _write(tmp_path / "checkout.spec.ts", 'test("checkout", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 2
    paths = sorted(r.relative_path for r in result)
    assert paths == ["checkout.spec.ts", "login.spec.ts"]


def test_list_test_ts_files(tmp_path):
    _write(tmp_path / "auth.test.ts", 'test("auth", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 1
    assert result[0].relative_path == "auth.test.ts"


def test_list_nested_files(tmp_path):
    _write(tmp_path / "auth" / "login.spec.ts", 'test("login", () => {});')
    _write(tmp_path / "auth" / "signup.spec.ts", 'test("signup", () => {});')

    result = list_test_files(tmp_path)
    paths = sorted(r.relative_path for r in result)
    assert len(paths) == 2
    assert "auth/login.spec.ts" in paths
    assert "auth/signup.spec.ts" in paths


def test_list_ignores_non_test_files(tmp_path):
    _write(tmp_path / "utils.ts", "export const foo = 1;")
    _write(tmp_path / "fixtures.ts", "export const test = base.extend({});")
    _write(tmp_path / "login.spec.ts", 'test("login", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 1
    assert result[0].relative_path == "login.spec.ts"


def test_list_empty_dir(tmp_path):
    result = list_test_files(tmp_path)
    assert result == []


def test_list_includes_js_files(tmp_path):
    _write(tmp_path / "legacy.spec.js", 'test("legacy", () => {});')
    _write(tmp_path / "modern.test.js", 'test("modern", () => {});')

    result = list_test_files(tmp_path)
    assert len(result) == 2


def test_list_custom_patterns(tmp_path):
    _write(tmp_path / "my.e2e.ts", 'test("e2e", () => {});')
    _write(tmp_path / "login.spec.ts", 'test("login", () => {});')

    result = list_test_files(tmp_path, patterns=["**/*.e2e.ts"])
    assert len(result) == 1
    assert result[0].relative_path == "my.e2e.ts"


def test_list_returns_metadata(tmp_path):
    content = 'import { test } from "@playwright/test";\ntest("a", () => {});\n'
    file_path = tmp_path / "a.spec.ts"
    _write(file_path, content)

    result = list_test_files(tmp_path)
    assert len(result) == 1
    info = result[0]
    assert isinstance(info, TestFileInfo)
    assert info.size_bytes == len(file_path.read_bytes())
    assert info.line_count == 2
    assert str(tmp_path) in info.path
