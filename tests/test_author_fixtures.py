"""Tests for fixture detection and scaffolding (spec section 5.2)."""

import os

from e2e_agent.author.fixtures import (
    detect_fixture_status,
    scaffold_auth_fixture,
    scaffold_test_fixtures,
)


def test_detect_no_fixtures(tmp_path):
    test_dir = str(tmp_path / "tests")
    os.makedirs(test_dir, exist_ok=True)
    status = detect_fixture_status(test_dir)
    assert status.has_auth is False
    assert status.has_fixtures is False
    assert status.auth_path is None
    assert status.fixtures_path is None


def test_detect_has_auth(tmp_path):
    test_dir = tmp_path / "tests"
    support = test_dir / "support"
    support.mkdir(parents=True)
    (support / "auth.ts").write_text("export function login() {}")
    status = detect_fixture_status(str(test_dir))
    assert status.has_auth is True
    assert status.auth_path is not None
    assert status.auth_path.endswith("auth.ts")


def test_detect_has_fixtures(tmp_path):
    test_dir = tmp_path / "tests"
    support = test_dir / "support"
    support.mkdir(parents=True)
    (support / "fixtures.ts").write_text("export const test = base.extend({});")
    status = detect_fixture_status(str(test_dir))
    assert status.has_fixtures is True
    assert status.fixtures_path is not None


def test_detect_has_both(tmp_path):
    test_dir = tmp_path / "tests"
    support = test_dir / "support"
    support.mkdir(parents=True)
    (support / "auth.ts").write_text("export function login() {}")
    (support / "fixtures.ts").write_text("export const test = base.extend({});")
    status = detect_fixture_status(str(test_dir))
    assert status.has_auth is True
    assert status.has_fixtures is True


def test_detect_no_support_dir(tmp_path):
    test_dir = str(tmp_path / "tests")
    os.makedirs(test_dir, exist_ok=True)
    status = detect_fixture_status(test_dir)
    assert status.has_auth is False
    assert status.has_fixtures is False


def test_scaffold_auth_fixture_content():
    content = scaffold_auth_fixture()
    assert "import" in content
    assert "Page" in content
    assert "login" in content
    assert "async" in content


def test_scaffold_test_fixtures_content():
    content = scaffold_test_fixtures()
    assert "import" in content
    assert "base" in content or "test" in content
    assert "export" in content


def test_scaffold_auth_has_playwright_import():
    content = scaffold_auth_fixture()
    assert "@playwright/test" in content
