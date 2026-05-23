# tests/test_cli_kb.py
"""Tests for the e2e-agent kb CLI subcommand."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from e2e_agent.cli.kb_cmd import (
    cmd_kb_delete,
    cmd_kb_export,
    cmd_kb_import,
    cmd_kb_list,
    cmd_kb_prune,
    cmd_kb_stats,
    format_entry_row,
    open_store,
)
from e2e_agent.cli.main import async_main, build_parser
from e2e_agent.enums import EntryKind
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore


class TestKbParser:
    def test_kb_list_default(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "list"])
        assert args.command == "kb"
        assert args.kb_command == "list"
        assert args.kind is None
        assert args.json is False

    def test_kb_list_with_kind(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "list", "--kind", "selector_map"])
        assert args.kind == "selector_map"

    def test_kb_list_json(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "list", "--json"])
        assert args.json is True

    def test_kb_stats(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "stats"])
        assert args.kb_command == "stats"

    def test_kb_stats_json(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "stats", "--json"])
        assert args.json is True

    def test_kb_export_default(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "export"])
        assert args.kb_command == "export"
        assert args.output is None

    def test_kb_export_with_output(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "export", "--output", "dump.json"])
        assert args.output == "dump.json"

    def test_kb_import(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "import", "dump.json"])
        assert args.kb_command == "import"
        assert args.file == "dump.json"

    def test_kb_prune_default(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "prune"])
        assert args.kb_command == "prune"
        assert args.dry_run is False

    def test_kb_prune_dry_run(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "prune", "--dry-run"])
        assert args.dry_run is True

    def test_kb_delete(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "delete", "selector_map", "login-form"])
        assert args.kb_command == "delete"
        assert args.kind == "selector_map"
        assert args.key == "login-form"


class TestOpenStore:
    def test_open_store_creates_db(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        store, close = open_store(tmp_path)
        assert isinstance(store, KnowledgeStore)
        close()

    def test_open_store_missing_dir_raises(self, tmp_path: Path):
        with pytest.raises(SystemExit):
            open_store(tmp_path / "nonexistent")


class TestFormatEntryRow:
    def test_format_row(self):
        row = format_entry_row(
            kind="selector_map",
            key="login-form",
            sha="abcdef1234567890",
            size_bytes=1234,
            updated_at=1700000000.0,
        )
        assert "selector_map" in row
        assert "login-form" in row
        assert "abcdef12" in row  # sha truncated to 8 chars
        assert "1.2 KB" in row


class TestCmdKbList:
    @pytest.fixture
    def populated_store(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        db = tmp_path / ".e2e-agent" / "knowledge.sqlite"
        backend = SqliteStore(db)
        store = KnowledgeStore(backend=backend)
        store.put(EntryKind.SELECTOR_MAP, "sel-1", sha="aaa111", payload={"s": "a"})
        store.put(EntryKind.COVERAGE_MAP, "cov-1", sha="bbb222", payload={"c": "b"})
        store.close()
        backend.close()
        return tmp_path

    async def test_list_all(self, populated_store: Path, capsys):
        code = await cmd_kb_list(project_root=populated_store, kind=None, as_json=False)
        assert code == 0
        out = capsys.readouterr().out
        assert "selector_map" in out
        assert "coverage_map" in out
        assert "sel-1" in out
        assert "cov-1" in out

    async def test_list_filtered_by_kind(self, populated_store: Path, capsys):
        code = await cmd_kb_list(project_root=populated_store, kind="selector_map", as_json=False)
        assert code == 0
        out = capsys.readouterr().out
        assert "selector_map" in out
        assert "sel-1" in out
        assert "cov-1" not in out

    async def test_list_json(self, populated_store: Path, capsys):
        code = await cmd_kb_list(project_root=populated_store, kind=None, as_json=True)
        assert code == 0
        out = capsys.readouterr().out
        data = json.loads(out)
        assert isinstance(data, list)
        assert len(data) == 2
        kinds = {e["kind"] for e in data}
        assert "selector_map" in kinds
        assert "coverage_map" in kinds

    async def test_list_empty_store(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_kb_list(project_root=tmp_path, kind=None, as_json=False)
        assert code == 0
        out = capsys.readouterr().out
        assert "No entries" in out

    async def test_list_invalid_kind(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_kb_list(project_root=tmp_path, kind="bogus_kind", as_json=False)
        assert code == 40  # CONFIG_ERROR
        err = capsys.readouterr().err
        assert "Invalid kind" in err


class TestCmdKbStats:
    @pytest.fixture
    def populated_store(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        db = tmp_path / ".e2e-agent" / "knowledge.sqlite"
        backend = SqliteStore(db)
        store = KnowledgeStore(backend=backend)
        store.put(EntryKind.SELECTOR_MAP, "s1", sha="a", payload={"x": 1})
        store.put(EntryKind.SELECTOR_MAP, "s2", sha="b", payload={"x": 2})
        store.put(EntryKind.COVERAGE_MAP, "c1", sha="c", payload={"y": 1})
        store.close()
        backend.close()
        return tmp_path

    async def test_stats_human(self, populated_store: Path, capsys):
        code = await cmd_kb_stats(project_root=populated_store, as_json=False)
        assert code == 0
        out = capsys.readouterr().out
        assert "3" in out  # total entries
        assert "selector_map" in out
        assert "coverage_map" in out

    async def test_stats_json(self, populated_store: Path, capsys):
        code = await cmd_kb_stats(project_root=populated_store, as_json=True)
        assert code == 0
        out = capsys.readouterr().out
        data = json.loads(out)
        assert data["total_entries"] == 3
        assert data["entries_by_kind"]["selector_map"] == 2
        assert data["entries_by_kind"]["coverage_map"] == 1
        assert "total_size_bytes" in data

    async def test_stats_empty_store(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_kb_stats(project_root=tmp_path, as_json=False)
        assert code == 0
        out = capsys.readouterr().out
        assert "0" in out


class TestCmdKbExport:
    @pytest.fixture
    def populated_store(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        db = tmp_path / ".e2e-agent" / "knowledge.sqlite"
        backend = SqliteStore(db)
        store = KnowledgeStore(backend=backend)
        store.put(EntryKind.SELECTOR_MAP, "sel-1", sha="aaa", payload={"s": "x"})
        store.close()
        backend.close()
        return tmp_path

    async def test_export_stdout(self, populated_store: Path, capsys):
        code = await cmd_kb_export(project_root=populated_store, output=None)
        assert code == 0
        out = capsys.readouterr().out
        data = json.loads(out)
        assert data["schema_version"] == 1
        assert len(data["entries"]) == 1
        assert data["entries"][0]["kind"] == "selector_map"

    async def test_export_to_file(self, populated_store: Path, capsys):
        outfile = populated_store / "dump.json"
        code = await cmd_kb_export(project_root=populated_store, output=str(outfile))
        assert code == 0
        assert outfile.exists()
        data = json.loads(outfile.read_text(encoding="utf-8"))
        assert data["schema_version"] == 1
        assert len(data["entries"]) == 1
        err = capsys.readouterr().err
        assert str(outfile) in err or "dump.json" in err  # confirmation message on stderr

    async def test_export_empty(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_kb_export(project_root=tmp_path, output=None)
        assert code == 0
        out = capsys.readouterr().out
        data = json.loads(out)
        assert data["entries"] == []


class TestCmdKbImport:
    async def test_import_file(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        dump = {
            "schema_version": 1,
            "exported_at": time.time(),
            "entries": [
                {
                    "kind": "selector_map",
                    "key": "imp-1",
                    "sha": "xyz",
                    "payload": {"val": 42},
                    "version_counter": 1,
                    "schema_version": 1,
                    "created_at": 1700000000.0,
                    "updated_at": 1700000000.0,
                    "last_accessed_at": 1700000000.0,
                    "size_bytes": 10,
                },
            ],
        }
        infile = tmp_path / "import.json"
        infile.write_text(json.dumps(dump), encoding="utf-8")

        code = await cmd_kb_import(project_root=tmp_path, file=str(infile))
        assert code == 0
        out = capsys.readouterr().out
        assert "1" in out  # imported count

        # Verify entry exists
        store, close = open_store(tmp_path)
        try:
            entry = store.get(EntryKind.SELECTOR_MAP, "imp-1")
            assert entry is not None
            assert entry.payload == {"val": 42}
        finally:
            close()

    async def test_import_missing_file(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_kb_import(project_root=tmp_path, file=str(tmp_path / "nope.json"))
        assert code == 40  # CONFIG_ERROR
        err = capsys.readouterr().err
        assert "not found" in err.lower() or "No such file" in err

    async def test_import_invalid_json(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("not json!", encoding="utf-8")
        code = await cmd_kb_import(project_root=tmp_path, file=str(bad_file))
        assert code == 40  # CONFIG_ERROR
        err = capsys.readouterr().err
        assert "JSON" in err or "json" in err

    async def test_import_bad_schema_version(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        dump = {"schema_version": 999, "exported_at": 0, "entries": []}
        infile = tmp_path / "future.json"
        infile.write_text(json.dumps(dump), encoding="utf-8")
        code = await cmd_kb_import(project_root=tmp_path, file=str(infile))
        assert code == 40
        err = capsys.readouterr().err
        assert "newer" in err.lower() or "schema" in err.lower()


class TestCmdKbPrune:
    @pytest.fixture
    def store_with_stale(self, tmp_path: Path):
        """Store with a stale flaky_notes entry (accessed 100 days ago)."""
        (tmp_path / ".e2e-agent").mkdir()
        db = tmp_path / ".e2e-agent" / "knowledge.sqlite"
        backend = SqliteStore(db)
        store = KnowledgeStore(backend=backend, flaky_ttl_days=90)
        store.put(EntryKind.FLAKY_NOTES, "old-note", sha="old", payload={"note": "stale"})
        # Manually backdate the last_accessed_at to 100 days ago
        backend._conn.execute(
            "UPDATE knowledge_entries SET last_accessed_at = ? WHERE key = ?",
            (time.time() - 100 * 86400, "old-note"),
        )
        backend._conn.commit()
        store.put(EntryKind.SELECTOR_MAP, "fresh", sha="new", payload={"s": "ok"})
        store.close()
        backend.close()
        return tmp_path

    async def test_prune_expires_stale(self, store_with_stale: Path, capsys):
        code = await cmd_kb_prune(project_root=store_with_stale, dry_run=False)
        assert code == 0
        out = capsys.readouterr().out
        assert "Expired: 1" in out

        # Verify stale entry removed
        store, close = open_store(store_with_stale)
        try:
            assert store.get(EntryKind.FLAKY_NOTES, "old-note") is None
            assert store.get(EntryKind.SELECTOR_MAP, "fresh") is not None
        finally:
            close()

    async def test_prune_dry_run(self, store_with_stale: Path, capsys):
        code = await cmd_kb_prune(project_root=store_with_stale, dry_run=True)
        assert code == 0
        out = capsys.readouterr().out
        assert "dry run" in out.lower() or "would" in out.lower()

        # Verify nothing was actually deleted
        store, close = open_store(store_with_stale)
        try:
            assert store.get(EntryKind.FLAKY_NOTES, "old-note") is not None
        finally:
            close()

    async def test_prune_nothing_to_do(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_kb_prune(project_root=tmp_path, dry_run=False)
        assert code == 0
        out = capsys.readouterr().out
        assert "Evicted: 0" in out
        assert "Expired: 0" in out


class TestCmdKbDelete:
    @pytest.fixture
    def populated_store(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        db = tmp_path / ".e2e-agent" / "knowledge.sqlite"
        backend = SqliteStore(db)
        store = KnowledgeStore(backend=backend)
        store.put(EntryKind.SELECTOR_MAP, "del-me", sha="aaa", payload={"s": "x"})
        store.put(EntryKind.SELECTOR_MAP, "keep-me", sha="bbb", payload={"s": "y"})
        store.close()
        backend.close()
        return tmp_path

    async def test_delete_existing(self, populated_store: Path, capsys):
        code = await cmd_kb_delete(project_root=populated_store, kind="selector_map", key="del-me")
        assert code == 0
        out = capsys.readouterr().out
        assert "Deleted" in out

        store, close = open_store(populated_store)
        try:
            assert store.get(EntryKind.SELECTOR_MAP, "del-me") is None
            assert store.get(EntryKind.SELECTOR_MAP, "keep-me") is not None
        finally:
            close()

    async def test_delete_nonexistent(self, populated_store: Path, capsys):
        code = await cmd_kb_delete(
            project_root=populated_store, kind="selector_map", key="no-such-key"
        )
        assert code == 0
        out = capsys.readouterr().out
        assert "not found" in out.lower() or "No entry" in out

    async def test_delete_invalid_kind(self, tmp_path: Path, capsys):
        (tmp_path / ".e2e-agent").mkdir()
        code = await cmd_kb_delete(project_root=tmp_path, kind="bogus", key="k")
        assert code == 40  # CONFIG_ERROR
        err = capsys.readouterr().err
        assert "Invalid kind" in err


class TestKbAsyncMainDispatch:
    async def test_kb_list_via_main(self, tmp_path: Path, capsys, monkeypatch):
        (tmp_path / ".e2e-agent").mkdir()
        monkeypatch.chdir(tmp_path)
        code = await async_main(["kb", "list"])
        assert code == 0
        out = capsys.readouterr().out
        assert "No entries" in out

    async def test_kb_stats_via_main(self, tmp_path: Path, capsys, monkeypatch):
        (tmp_path / ".e2e-agent").mkdir()
        monkeypatch.chdir(tmp_path)
        code = await async_main(["kb", "stats"])
        assert code == 0
        out = capsys.readouterr().out
        assert "0" in out

    async def test_kb_export_via_main(self, tmp_path: Path, capsys, monkeypatch):
        (tmp_path / ".e2e-agent").mkdir()
        monkeypatch.chdir(tmp_path)
        code = await async_main(["kb", "export"])
        assert code == 0
        out = capsys.readouterr().out
        data = json.loads(out)
        assert data["schema_version"] == 1

    async def test_kb_prune_via_main(self, tmp_path: Path, capsys, monkeypatch):
        (tmp_path / ".e2e-agent").mkdir()
        monkeypatch.chdir(tmp_path)
        code = await async_main(["kb", "prune"])
        assert code == 0

    async def test_kb_delete_via_main(self, tmp_path: Path, capsys, monkeypatch):
        (tmp_path / ".e2e-agent").mkdir()
        monkeypatch.chdir(tmp_path)
        code = await async_main(["kb", "delete", "selector_map", "nonexistent"])
        assert code == 0

    async def test_kb_import_via_main(self, tmp_path: Path, capsys, monkeypatch):
        (tmp_path / ".e2e-agent").mkdir()
        dump = {"schema_version": 1, "exported_at": 0, "entries": []}
        f = tmp_path / "empty.json"
        f.write_text(json.dumps(dump), encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        code = await async_main(["kb", "import", str(f)])
        assert code == 0


class TestKbRoundTrip:
    async def test_export_delete_import_round_trip(self, tmp_path: Path, capsys):
        """Full round-trip: populate → export → delete → import → verify."""
        (tmp_path / ".e2e-agent").mkdir()

        # 1. Populate store
        db = tmp_path / ".e2e-agent" / "knowledge.sqlite"
        backend = SqliteStore(db)
        store = KnowledgeStore(backend=backend)
        store.put(EntryKind.SELECTOR_MAP, "rt-sel", sha="s1", payload={"x": 1})
        store.put(EntryKind.COVERAGE_MAP, "rt-cov", sha="s2", payload={"y": 2})
        store.put(EntryKind.FLAKY_NOTES, "rt-flk", sha="s3", payload={"z": 3})
        store.close()
        backend.close()

        # 2. Export to file
        dump_path = tmp_path / "round-trip.json"
        code = await cmd_kb_export(project_root=tmp_path, output=str(dump_path))
        assert code == 0
        assert dump_path.exists()
        capsys.readouterr()  # clear

        # 3. Delete all entries
        for kind, key in [
            ("selector_map", "rt-sel"),
            ("coverage_map", "rt-cov"),
            ("flaky_notes", "rt-flk"),
        ]:
            code = await cmd_kb_delete(project_root=tmp_path, kind=kind, key=key)
            assert code == 0
        capsys.readouterr()  # clear

        # 4. Verify empty
        code = await cmd_kb_list(project_root=tmp_path, kind=None, as_json=True)
        assert code == 0
        out = capsys.readouterr().out
        assert json.loads(out) == []

        # 5. Import from file
        code = await cmd_kb_import(project_root=tmp_path, file=str(dump_path))
        assert code == 0
        capsys.readouterr()  # clear

        # 6. Verify restored
        code = await cmd_kb_list(project_root=tmp_path, kind=None, as_json=True)
        assert code == 0
        out = capsys.readouterr().out
        restored = json.loads(out)
        assert len(restored) == 3
        restored_keys = {(e["kind"], e["key"]) for e in restored}
        assert ("selector_map", "rt-sel") in restored_keys
        assert ("coverage_map", "rt-cov") in restored_keys
        assert ("flaky_notes", "rt-flk") in restored_keys
