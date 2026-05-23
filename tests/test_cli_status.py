"""Tests for the status CLI command."""

from __future__ import annotations

import json
from pathlib import Path

from e2e_agent.cli.exit_codes import SUCCESS
from e2e_agent.cli.status_cmd import cmd_status, read_lock


class TestReadLock:
    def test_returns_none_when_no_lock(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        assert read_lock(tmp_path) is None

    def test_returns_lock_data(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        lock_path = tmp_path / ".e2e-agent" / "lock"
        lock_path.write_text(json.dumps({"job_id": "j1", "pid": 12345}))
        data = read_lock(tmp_path)
        assert data is not None
        assert data["job_id"] == "j1"
        assert data["pid"] == 12345

    def test_returns_none_on_corrupt_lock(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        (tmp_path / ".e2e-agent" / "lock").write_text("not json")
        assert read_lock(tmp_path) is None

    def test_returns_none_on_non_dict_json(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        (tmp_path / ".e2e-agent" / "lock").write_text("123")
        assert read_lock(tmp_path) is None

    def test_returns_none_when_no_e2e_dir(self, tmp_path: Path):
        assert read_lock(tmp_path) is None


class TestCmdStatus:
    async def test_no_active_job(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_status(project_root=tmp_path)
        assert code == SUCCESS
        captured = capsys.readouterr()
        assert "no active job" in captured.out.lower()

    async def test_active_job(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        lock_path = tmp_path / ".e2e-agent" / "lock"
        lock_path.write_text(json.dumps({"job_id": "j1", "pid": 12345}))
        code = await cmd_status(project_root=tmp_path)
        assert code == SUCCESS
        captured = capsys.readouterr()
        assert "j1" in captured.out
        assert "12345" in captured.out

    async def test_no_e2e_dir(self, tmp_path: Path, capsys):
        code = await cmd_status(project_root=tmp_path)
        assert code == SUCCESS
        captured = capsys.readouterr()
        assert "not initialized" in captured.out.lower()
