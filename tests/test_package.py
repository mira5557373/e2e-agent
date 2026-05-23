"""Package-level verification tests for e2e_agent."""

from __future__ import annotations

import dataclasses  # noqa: F401 — used in later test classes
import importlib  # noqa: F401 — used in later test classes
import inspect  # noqa: F401 — used in later test classes
import pkgutil  # noqa: F401 — used in later test classes
import re as re_mod  # noqa: F401 — used in later test classes
import tomllib  # noqa: F401 — used in later test classes
from pathlib import Path  # noqa: F401 — used in later test classes

import pytest  # noqa: F401

import e2e_agent
import e2e_agent.events  # noqa: F401 — used in later test classes
from e2e_agent.config import ProjectConfig, default_config_dict, load_config  # noqa: F401
from e2e_agent.exceptions import ConfigError  # noqa: F401


class TestRootPackageAPI:
    def test_root_package_has_all(self):
        assert hasattr(e2e_agent, "__all__")
        assert len(e2e_agent.__all__) >= 30

    def test_root_all_items_importable(self):
        for name in e2e_agent.__all__:
            assert hasattr(e2e_agent, name), f"{name} in __all__ but not importable"

    def test_root_all_sorted(self):
        non_dunder = [n for n in e2e_agent.__all__ if not n.startswith("_")]
        assert non_dunder == sorted(non_dunder)


class TestPEP561:
    def test_py_typed_exists(self):
        pkg_dir = Path(e2e_agent.__file__).parent
        assert (pkg_dir / "py.typed").exists()


class TestVersionConsistency:
    def test_version_matches_pyproject(self):
        pyproject = Path(__file__).parent.parent / "pyproject.toml"
        with pyproject.open("rb") as f:
            data = tomllib.load(f)
        assert e2e_agent.__version__ == data["project"]["version"]


class TestCircularImports:
    def test_no_circular_imports(self):
        pkg_dir = Path(e2e_agent.__file__).parent
        for info in pkgutil.walk_packages([str(pkg_dir)], prefix="e2e_agent."):
            importlib.import_module(info.name)


class TestIndexerExports:
    def test_indexer_exports_extraction_functions(self):
        from e2e_agent.indexer import __all__ as idx_all

        expected = {
            "extract_routes",
            "extract_endpoints",
            "extract_components",
            "build_generic_index",
        }
        assert expected.issubset(set(idx_all))


class TestEventProtocol:
    def test_all_events_have_base_fields(self):
        from e2e_agent.events import Event

        base_field_names = {f.name for f in dataclasses.fields(Event)}
        for name, cls in inspect.getmembers(e2e_agent.events, inspect.isclass):
            if issubclass(cls, Event) and cls is not Event:
                child_field_names = {f.name for f in dataclasses.fields(cls)}
                missing = base_field_names - child_field_names
                assert not missing, f"{name} missing base fields: {missing}"

    def test_all_events_have_event_type_default(self):
        from e2e_agent.events import Event

        for name, cls in inspect.getmembers(e2e_agent.events, inspect.isclass):
            if issubclass(cls, Event) and cls is not Event:
                fields = {f.name: f for f in dataclasses.fields(cls)}
                if "event_type" in fields:
                    f = fields["event_type"]
                    has_default = (
                        f.default is not dataclasses.MISSING
                        or f.default_factory is not dataclasses.MISSING
                    )
                    assert has_default, f"{name}.event_type has no default"


class TestSchemaVersionConsistency:
    def test_versioned_types_use_schema_version(self):
        from e2e_agent.types import (
            SCHEMA_VERSION,
            DraftSpec,
            FlowSpec,
            KnowledgeEntry,
            RunReport,
        )

        for cls in [FlowSpec, DraftSpec, RunReport, KnowledgeEntry]:
            fields = {f.name: f for f in dataclasses.fields(cls)}
            version_field = fields.get("version") or fields.get("schema_version")
            assert version_field is not None, f"{cls.__name__} has no version field"
            assert version_field.default == SCHEMA_VERSION, (
                f"{cls.__name__} version default != SCHEMA_VERSION"
            )


class TestProjectMetadata:
    def test_pyproject_metadata_consistent(self):
        pyproject = Path(__file__).parent.parent / "pyproject.toml"
        with pyproject.open("rb") as f:
            data = tomllib.load(f)
        proj = data["project"]
        assert proj["name"] == "e2e-agent"
        assert "e2e_agent" in data["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"]
        assert proj["requires-python"] == ">=3.11"
        assert "e2e-agent" in proj.get("scripts", {})

    def test_cli_subcommands_have_help(self):
        from e2e_agent.cli.main import build_parser

        parser = build_parser()
        for action in parser._subparsers._actions:
            if hasattr(action, "choices") and action.choices:
                for name, sub in action.choices.items():
                    assert sub.format_help(), f"subcommand '{name}' has no help text"

    def test_cli_version_output(self, capsys):
        from e2e_agent.cli.main import build_parser

        parser = build_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--version"])
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert e2e_agent.__version__ in captured.out


class TestSubpackageExports:
    SUBPACKAGES = [
        "e2e_agent.knowledge",
        "e2e_agent.indexer",
        "e2e_agent.tools",
        "e2e_agent.explorer",
        "e2e_agent.author",
        "e2e_agent.debugger",
        "e2e_agent.coordinator",
        "e2e_agent.runner",
        "e2e_agent.cli",
        "e2e_agent.skill",
        "e2e_agent.existing_tests",
    ]

    def test_all_subpackages_have_all(self):
        for mod_name in self.SUBPACKAGES:
            mod = importlib.import_module(mod_name)
            assert hasattr(mod, "__all__"), f"{mod_name} missing __all__"

    def test_all_subpackage_exports_importable(self):
        for mod_name in self.SUBPACKAGES:
            mod = importlib.import_module(mod_name)
            for name in mod.__all__:
                assert hasattr(mod, name), f"{mod_name}.{name} in __all__ but not importable"


class TestErrorMessageQuality:
    def test_missing_config_includes_path(self, tmp_path):
        missing = tmp_path / "nonexistent.yaml"
        with pytest.raises(ConfigError, match=re_mod.escape(str(missing))):
            load_config(missing)

    def test_invalid_base_url_includes_scheme(self):
        d = default_config_dict()
        d["base_url"] = "ftp://example.com"
        with pytest.raises(ConfigError, match="ftp"):
            ProjectConfig.model_validate(d)

    def test_missing_field_names_the_field(self):
        d = default_config_dict()
        del d["test_dir"]
        with pytest.raises(ConfigError, match="test_dir"):
            ProjectConfig.model_validate(d)

    def test_extra_field_names_the_field(self):
        d = default_config_dict()
        d["bogus_field"] = "value"
        with pytest.raises(ConfigError, match="bogus_field"):
            ProjectConfig.model_validate(d)
