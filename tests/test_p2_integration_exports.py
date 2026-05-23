"""P2 package export completeness tests.

Verifies all P2 packages have __all__, all symbols in __all__ are importable,
and the root package exports P2 symbols.
"""

from __future__ import annotations

import importlib

import pytest

P2_PACKAGES = [
    "e2e_agent.human",
    "e2e_agent.recipes",
    "e2e_agent.cdp",
    "e2e_agent.audit",
]

P2_MODULES = [
    "e2e_agent.checkpoint",
]


class TestP2PackageAllCompleteness:
    """Every P2 package has __all__ and exports are importable."""

    @pytest.mark.parametrize("pkg", P2_PACKAGES)
    def test_package_has_all(self, pkg: str):
        mod = importlib.import_module(pkg)
        assert hasattr(mod, "__all__"), f"{pkg} missing __all__"
        assert len(mod.__all__) >= 1, f"{pkg}.__all__ is empty"

    @pytest.mark.parametrize("pkg", P2_PACKAGES)
    def test_all_symbols_importable(self, pkg: str):
        mod = importlib.import_module(pkg)
        for name in mod.__all__:
            assert hasattr(mod, name), f"{pkg}.{name} in __all__ but not importable"

    @pytest.mark.parametrize("mod_path", P2_MODULES)
    def test_module_has_all(self, mod_path: str):
        mod = importlib.import_module(mod_path)
        assert hasattr(mod, "__all__"), f"{mod_path} missing __all__"
        for name in mod.__all__:
            assert hasattr(mod, name), f"{mod_path}.{name} in __all__ but not importable"


class TestP2SpecificExports:
    """Key P2 symbols are importable from their packages."""

    def test_human_exports(self):
        from e2e_agent.human import ChoiceManager, ChoiceRequest, ChoiceResponse, run_stdin_reader

        assert ChoiceManager is not None
        assert ChoiceRequest is not None
        assert ChoiceResponse is not None
        assert callable(run_stdin_reader)

    def test_recipes_exports(self):
        from e2e_agent.recipes import (
            Recipe,
            RecipeConcern,
            RecipeMatch,
            format_recipes_excerpt,
            load_builtin_recipes,
            resolve_login_recipe,
            select_best_recipes,
        )

        assert Recipe is not None
        assert RecipeConcern is not None
        assert RecipeMatch is not None
        assert callable(load_builtin_recipes)
        assert callable(select_best_recipes)
        assert callable(resolve_login_recipe)
        assert callable(format_recipes_excerpt)

    def test_cdp_exports(self):
        from e2e_agent.cdp import (
            CdpClient,
            ScreencastConfig,
            ScreencastSession,
            ScreencastStartResult,
            ScreencastStopResult,
            register_cdp_screencast_tools,
        )

        assert CdpClient is not None
        assert ScreencastConfig is not None
        assert ScreencastSession is not None
        assert ScreencastStartResult is not None
        assert ScreencastStopResult is not None
        assert callable(register_cdp_screencast_tools)

    def test_audit_exports(self):
        from e2e_agent.audit import (
            A11yResult,
            A11yViolation,
            AuditSummary,
            LighthouseResult,
            VisualDiff,
            VisualResult,
        )

        assert A11yResult is not None
        assert A11yViolation is not None
        assert AuditSummary is not None
        assert LighthouseResult is not None
        assert VisualDiff is not None
        assert VisualResult is not None

    def test_checkpoint_exports(self):
        from e2e_agent.checkpoint import CheckpointWriter, NullCheckpointWriter

        assert CheckpointWriter is not None
        assert NullCheckpointWriter is not None
        noop = NullCheckpointWriter()
        assert isinstance(noop, CheckpointWriter)


class TestP2EventExports:
    """P2 event classes importable from e2e_agent.events."""

    def test_repair_started_importable(self):
        from e2e_agent.events import RepairStarted

        assert RepairStarted is not None

    def test_screencast_frame_importable(self):
        from e2e_agent.events import ScreencastFrame

        assert ScreencastFrame is not None

    def test_choice_events_importable(self):
        from e2e_agent.events import ChoiceRequested, ChoiceResolved

        assert ChoiceRequested is not None
        assert ChoiceResolved is not None

    def test_audit_events_importable(self):
        from e2e_agent.events import A11yReport, LighthouseReport, VisualRegression

        assert A11yReport is not None
        assert VisualRegression is not None
        assert LighthouseReport is not None


class TestP2RootPackageExports:
    """Root e2e_agent package exports P2 additions."""

    def test_root_has_all(self):
        import e2e_agent

        assert hasattr(e2e_agent, "__all__")

    def test_audit_summary_in_root(self):
        from e2e_agent import AuditSummary

        assert AuditSummary is not None

    def test_recipe_types_in_root(self):
        from e2e_agent import Recipe, RecipeConcern

        assert Recipe is not None
        assert RecipeConcern is not None

    def test_no_circular_imports(self):
        """Import every P2 subpackage without circular import errors."""
        for pkg in P2_PACKAGES + P2_MODULES:
            mod = importlib.import_module(pkg)
            assert mod is not None
