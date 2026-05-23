"""Tests for the doctor CLI command."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import yaml

from e2e_agent.cli.doctor_cmd import (
    DoctorCheck,
    check_api_key,
    check_config,
    check_node,
    check_npx,
    check_playwright,
    check_tool_registry,
    cmd_doctor,
    format_checks,
)
from e2e_agent.cli.exit_codes import SUCCESS


class TestDoctorCheck:
    def test_pass_check(self):
        c = DoctorCheck(name="test", status="pass", message="ok")
        assert c.status == "pass"
        assert c.name == "test"

    def test_fail_check(self):
        c = DoctorCheck(name="test", status="fail", message="missing")
        assert c.status == "fail"

    def test_warn_check(self):
        c = DoctorCheck(name="test", status="warn", message="degraded")
        assert c.status == "warn"


class TestCheckNode:
    async def test_node_found(self):
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"v20.11.0\n", b"")
        mock_proc.returncode = 0
        with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await check_node()
        assert result.status == "pass"
        assert "v20.11.0" in result.message

    async def test_node_not_found(self):
        with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError):
            result = await check_node()
        assert result.status == "fail"


class TestCheckNpx:
    async def test_npx_found(self):
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"10.4.0\n", b"")
        mock_proc.returncode = 0
        with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await check_npx()
        assert result.status == "pass"

    async def test_npx_not_found(self):
        with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError):
            result = await check_npx()
        assert result.status == "fail"


class TestCheckPlaywright:
    async def test_playwright_found(self):
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"Version 1.42.0\n", b"")
        mock_proc.returncode = 0
        with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await check_playwright()
        assert result.status == "pass"

    async def test_playwright_not_found(self):
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"", b"not found\n")
        mock_proc.returncode = 1
        with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
            result = await check_playwright()
        assert result.status == "fail"


class TestCheckConfig:
    def test_valid_config(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        cfg_path = tmp_path / ".e2e-agent" / "config.yaml"
        from e2e_agent.config import default_config_dict

        cfg_path.write_text(yaml.dump(default_config_dict()), encoding="utf-8")
        result = check_config(tmp_path)
        assert result.status == "pass"

    def test_missing_config(self, tmp_path: Path):
        result = check_config(tmp_path)
        assert result.status == "fail"
        assert "not found" in result.message.lower()

    def test_invalid_config(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        (tmp_path / ".e2e-agent" / "config.yaml").write_text("not: valid: config:")
        result = check_config(tmp_path)
        assert result.status == "fail"


class TestCheckApiKey:
    def test_api_key_present(self):
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test-123"}):
            result = check_api_key()
        assert result.status == "pass"

    def test_api_key_missing(self):
        with patch.dict("os.environ", {}, clear=True):
            result = check_api_key()
        assert result.status == "fail"

    def test_api_key_empty(self):
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": ""}):
            result = check_api_key()
        assert result.status == "fail"


class TestFormatChecks:
    def test_all_pass(self):
        checks = [
            DoctorCheck("node", "pass", "v20.11.0"),
            DoctorCheck("npx", "pass", "10.4.0"),
        ]
        output = format_checks(checks)
        assert "[pass]" in output
        assert "2/2" in output

    def test_one_fail(self):
        checks = [
            DoctorCheck("node", "pass", "v20.11.0"),
            DoctorCheck("npx", "fail", "not found"),
        ]
        output = format_checks(checks)
        assert "[fail]" in output
        assert "1/2" in output

    def test_warn_counted(self):
        checks = [
            DoctorCheck("node", "pass", "v20.11.0"),
            DoctorCheck("base_url", "warn", "connection refused"),
        ]
        output = format_checks(checks)
        assert "[warn]" in output


class TestCmdDoctor:
    async def test_returns_zero_when_all_pass(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        from e2e_agent.config import default_config_dict

        cfg_path = tmp_path / ".e2e-agent" / "config.yaml"
        cfg_path.write_text(yaml.dump(default_config_dict()), encoding="utf-8")

        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"v20.11.0\n", b"")
        mock_proc.returncode = 0

        with (
            patch("asyncio.create_subprocess_exec", return_value=mock_proc),
            patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test"}),
        ):
            code = await cmd_doctor(project_root=tmp_path)
        assert code == SUCCESS

    async def test_returns_one_when_any_fail(self, tmp_path: Path, capsys):
        with (
            patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError),
            patch.dict("os.environ", {}, clear=True),
        ):
            code = await cmd_doctor(project_root=tmp_path)
        assert code == 1


class TestCheckToolRegistry:
    def test_tool_registry_check_passes(self):
        result = check_tool_registry()
        assert result.status == "pass"
        assert "tools registered" in result.message.lower()

    def test_tool_registry_check_reports_minimum_count(self):
        import re

        result = check_tool_registry()
        count = int(re.search(r"(\d+)", result.message).group(1))
        assert count >= 10, f"Expected >=10 P1 tool stubs, got {count}"
