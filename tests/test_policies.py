from pathlib import Path

import pytest

from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.policies import NetworkPolicy, PathPolicy


@pytest.fixture
def policy(tmp_path: Path) -> PathPolicy:
    (tmp_path / "tests").mkdir()
    (tmp_path / ".e2e-agent").mkdir()
    return PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[tmp_path / "tests", tmp_path / ".e2e-agent"],
        readable_paths=[tmp_path],
    )


def test_assert_writable_in_test_dir_ok(policy: PathPolicy, tmp_path: Path) -> None:
    policy.assert_writable(tmp_path / "tests" / "checkout.spec.ts")


def test_assert_writable_outside_test_dir_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    with pytest.raises(PathPolicyViolation):
        policy.assert_writable(tmp_path / "app" / "page.tsx")


def test_assert_patchable_in_e2e_agent_dir_ok(policy: PathPolicy, tmp_path: Path) -> None:
    policy.assert_patchable(tmp_path / ".e2e-agent" / "knowledge.sqlite")


def test_assert_patchable_outside_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    with pytest.raises(PathPolicyViolation):
        policy.assert_patchable(tmp_path / "src" / "main.py")


def test_assert_readable_within_root_ok(policy: PathPolicy, tmp_path: Path) -> None:
    policy.assert_readable(tmp_path / "package.json")


def test_assert_readable_outside_root_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    with pytest.raises(PathPolicyViolation):
        policy.assert_readable(tmp_path.parent / "other-project" / "secret")


def test_parent_traversal_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    # Even if the literal path looks scoped, resolving traversal must catch it
    sneaky = tmp_path / "tests" / ".." / ".." / "etc" / "passwd"
    with pytest.raises(PathPolicyViolation):
        policy.assert_writable(sneaky)


def test_symlink_escape_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    outside = tmp_path.parent / "escape-target"
    outside.mkdir(exist_ok=True)
    link = tmp_path / "tests" / "escape-link"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported on this platform / permissions")
    with pytest.raises(PathPolicyViolation):
        policy.assert_writable(link / "evil.spec.ts")


def test_network_policy_defaults() -> None:
    np = NetworkPolicy(base_url="https://app.example.com", allow_domains=[], deny_domains=[])
    assert np.block_external_by_default is True
    assert np.dry_run_destructive is False
    assert np.destructive_methods == ("POST", "PUT", "PATCH", "DELETE")
    assert np.destructive_path_allowlist == []


def test_is_destructive_get_is_not() -> None:
    np = NetworkPolicy(base_url="https://x", allow_domains=[], deny_domains=[],
                       dry_run_destructive=True)
    assert np.is_destructive("GET", "/anything") is False


def test_is_destructive_post_is_yes_unless_allowlisted() -> None:
    np = NetworkPolicy(
        base_url="https://x", allow_domains=[], deny_domains=[],
        dry_run_destructive=True,
        destructive_path_allowlist=["/api/safe-stub"],
    )
    assert np.is_destructive("POST", "/api/orders") is True
    assert np.is_destructive("POST", "/api/safe-stub") is False


def test_is_destructive_off_when_flag_disabled() -> None:
    np = NetworkPolicy(base_url="https://x", allow_domains=[], deny_domains=[],
                       dry_run_destructive=False)
    assert np.is_destructive("DELETE", "/api/users/1") is False


def test_is_domain_allowed_subdomain_wildcard() -> None:
    np = NetworkPolicy(
        base_url="https://app.example.com",
        allow_domains=["*.example.com", "cdn.partner.io"],
        deny_domains=["payments.example.com"],
    )
    assert np.is_domain_allowed("app.example.com") is True
    assert np.is_domain_allowed("staging.example.com") is True
    assert np.is_domain_allowed("cdn.partner.io") is True
    assert np.is_domain_allowed("evil.io") is False
    # Deny wins over wildcard
    assert np.is_domain_allowed("payments.example.com") is False
