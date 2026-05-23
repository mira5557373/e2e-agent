"""Tests for e2e_agent.skill.version — CLI version checking."""

import pytest

from e2e_agent.skill.version import CLI_MIN_VERSION, check_cli_version, parse_version


class TestParseVersion:
    """parse_version extracts a numeric tuple from version strings."""

    def test_three_part(self):
        assert parse_version("1.2.3") == (1, 2, 3)

    def test_two_part(self):
        assert parse_version("1.2") == (1, 2)

    def test_dev_suffix_stripped(self):
        assert parse_version("0.1.0.dev0") == (0, 1, 0)

    def test_rc_suffix_stripped(self):
        assert parse_version("1.0.0rc1") == (1, 0, 0)

    def test_v_prefix(self):
        assert parse_version("v1.2.3") == (1, 2, 3)

    def test_invalid_raises(self):
        with pytest.raises(ValueError, match="Invalid version"):
            parse_version("not-a-version")

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="Invalid version"):
            parse_version("")


class TestCheckCliVersion:
    """check_cli_version returns True when version >= min_version."""

    def test_exact_match(self):
        assert check_cli_version("0.1.0") is True

    def test_newer_patch(self):
        assert check_cli_version("0.1.1") is True

    def test_newer_major(self):
        assert check_cli_version("1.0.0") is True

    def test_older_patch(self):
        assert check_cli_version("0.0.9", min_version="0.1.0") is False

    def test_dev_version_accepted(self):
        assert check_cli_version("0.1.0.dev0") is True

    def test_custom_min_newer(self):
        assert check_cli_version("2.0.0", min_version="1.5.0") is True

    def test_custom_min_older(self):
        assert check_cli_version("1.4.9", min_version="1.5.0") is False


class TestCliMinVersion:
    """CLI_MIN_VERSION is a valid parseable version string."""

    def test_is_parseable(self):
        parts = parse_version(CLI_MIN_VERSION)
        assert len(parts) >= 2

    def test_matches_package_version(self):
        import e2e_agent

        assert check_cli_version(e2e_agent.__version__)
