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
