"""Integration tests for tool registry P1 completeness and permissions."""

import pytest

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import P1_TOOL_STUBS, register_p1_tools


@pytest.fixture()
def p1_registry() -> ToolRegistry:
    """Fresh ToolRegistry with all P1 stubs registered."""
    registry = ToolRegistry()
    register_p1_tools(registry)
    return registry


class TestP1ToolRegistration:
    """All P1 tools register without errors and are queryable."""

    def test_register_all_p1_stubs(self, p1_registry: ToolRegistry) -> None:
        all_tools = p1_registry.list_all()
        assert len(all_tools) == len(P1_TOOL_STUBS)

    def test_all_p1_groups_have_at_least_one_tool(self, p1_registry: ToolRegistry) -> None:
        for group in P1_ACTIVE_GROUPS:
            tools = p1_registry.list_group(group)
            assert len(tools) >= 1, f"Group {group} has no registered tools"

    def test_no_vision_or_audit_tools_in_p1(self, p1_registry: ToolRegistry) -> None:
        assert len(p1_registry.list_group(ToolGroup.VISION)) == 0
        assert len(p1_registry.list_group(ToolGroup.AUDIT)) == 0
        assert ToolGroup.VISION not in P1_ACTIVE_GROUPS
        assert ToolGroup.AUDIT not in P1_ACTIVE_GROUPS

    def test_all_stubs_have_positive_timeouts(self) -> None:
        for stub in P1_TOOL_STUBS:
            assert stub.timeout_s > 0, f"{stub.qualified_name} has no timeout"

    def test_each_stub_reachable_by_qualified_name(self, p1_registry: ToolRegistry) -> None:
        for stub in P1_TOOL_STUBS:
            found = p1_registry.get(stub.qualified_name)
            assert found is stub


class TestRoleToolMatrix:
    """Each subagent role gets the correct tools per spec section 6.4."""

    def test_coordinator_gets_human_only(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.COORDINATOR, p1_registry)
        groups = {t.group for t in tools}
        assert groups == {ToolGroup.HUMAN}

    def test_explorer_gets_read_only_groups(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.EXPLORER, p1_registry)
        groups = {t.group for t in tools}
        expected = {
            ToolGroup.BROWSER,
            ToolGroup.CDP,
            ToolGroup.SOURCE,
            ToolGroup.EXISTING_TESTS,
            ToolGroup.SELECTORS,
        }
        assert groups == expected

    def test_author_gets_fs_selectors_validation(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.AUTHOR, p1_registry)
        groups = {t.group for t in tools}
        assert ToolGroup.FS in groups
        assert ToolGroup.SELECTORS in groups
        assert ToolGroup.VALIDATION in groups
        assert ToolGroup.EXISTING_TESTS in groups
        assert ToolGroup.SOURCE in groups

    def test_debugger_gets_runner_and_cdp(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.DEBUGGER, p1_registry)
        groups = {t.group for t in tools}
        assert ToolGroup.PLAYWRIGHT_RUNNER in groups
        assert ToolGroup.CDP in groups
        assert ToolGroup.FS in groups
        assert ToolGroup.BROWSER in groups
        assert ToolGroup.SELECTORS in groups
        # AUDIT is in the matrix but NOT in P1_ACTIVE_GROUPS, so filtered out
        assert ToolGroup.AUDIT not in groups

    def test_author_source_restricted_to_read_grep(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.AUTHOR, p1_registry)
        source_tools = [t for t in tools if t.group == ToolGroup.SOURCE]
        names = {t.name for t in source_tools}
        assert names == {"read", "grep"}

    def test_debugger_browser_restricted_subset(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.DEBUGGER, p1_registry)
        browser_tools = [t for t in tools if t.group == ToolGroup.BROWSER]
        names = {t.name for t in browser_tools}
        assert names == {"snapshot", "screenshot", "wait"}

    def test_debugger_selectors_restricted_to_resolve(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.DEBUGGER, p1_registry)
        selector_tools = [t for t in tools if t.group == ToolGroup.SELECTORS]
        names = {t.name for t in selector_tools}
        assert names == {"resolve"}

    def test_author_fs_restricted_subset(self, p1_registry: ToolRegistry) -> None:
        tools = tools_for_role(SubagentRole.AUTHOR, p1_registry)
        fs_tools = [t for t in tools if t.group == ToolGroup.FS]
        names = {t.name for t in fs_tools}
        assert names == {"write_spec", "diff", "read"}


class TestToolIsolation:
    """No role can access tools outside its allowed groups."""

    @pytest.mark.parametrize("role", list(SubagentRole))
    def test_no_tools_from_disallowed_groups(
        self, role: SubagentRole, p1_registry: ToolRegistry
    ) -> None:
        allowed_groups = set(ROLE_TOOL_MATRIX.get(role, {}).keys()) & P1_ACTIVE_GROUPS
        tools = tools_for_role(role, p1_registry)
        for tool in tools:
            assert tool.group in allowed_groups, (
                f"Role {role} got tool {tool.qualified_name} from disallowed group {tool.group}"
            )

    def test_is_tool_allowed_rejects_unknown_group(self, p1_registry: ToolRegistry) -> None:
        # Explorer should not get FS tools
        fs_tool = p1_registry.get("fs.write_spec")
        assert not is_tool_allowed(SubagentRole.EXPLORER, fs_tool)

    def test_is_tool_allowed_rejects_restricted_name(self, p1_registry: ToolRegistry) -> None:
        # Author can only read/grep in SOURCE, not routes
        source_routes = p1_registry.get("source.routes")
        assert not is_tool_allowed(SubagentRole.AUTHOR, source_routes)


class TestDefaultTimeouts:
    """Every P1 active group has a default timeout."""

    def test_all_active_groups_have_timeout(self) -> None:
        for group in P1_ACTIVE_GROUPS:
            assert group in DEFAULT_TIMEOUTS, f"No default timeout for {group}"
            assert DEFAULT_TIMEOUTS[group] > 0


class TestP1PackageExports:
    """All P1 packages export their documented public API."""

    def test_coordinator_exports(self) -> None:
        from e2e_agent.coordinator import (
            BudgetLedger,
            CoordinatorConfig,
            CoordinatorSession,
            JobResult,
            build_run_report,
            coverage_skip,
            flow_key,
            run_one_flow,
            update_coverage,
        )

        assert all(
            callable(f)
            for f in [
                build_run_report,
                coverage_skip,
                flow_key,
                run_one_flow,
                update_coverage,
            ]
        )
        # Verify classes are importable (not callable checks — they're types)
        assert BudgetLedger is not None
        assert CoordinatorConfig is not None
        assert CoordinatorSession is not None
        assert JobResult is not None

    def test_explorer_exports(self) -> None:
        from e2e_agent.explorer import (
            CandidateFlow,
            ExplorerConfig,
            ExplorerSession,
            StoppingResult,
            candidate_to_flowspec,
            check_stopping,
            classify_priority,
            dedup_flows,
            intent_hash,
            is_api_route,
            quick_scan,
        )

        assert all(
            callable(f)
            for f in [
                candidate_to_flowspec,
                check_stopping,
                classify_priority,
                dedup_flows,
                intent_hash,
                is_api_route,
                quick_scan,
            ]
        )
        assert CandidateFlow is not None
        assert ExplorerConfig is not None
        assert ExplorerSession is not None
        assert StoppingResult is not None

    def test_author_exports(self) -> None:
        from e2e_agent.author import (
            AuthorConfig,
            AuthorResult,
            AuthorSession,
            FixtureStatus,
            RepairContext,
            ValidationResult,
            apply_failure_fix,
            build_selectors_used,
            derive_spec_path,
            detect_fixture_status,
            extract_imports,
            flow_group,
            flow_slug,
            generate_repair_diff,
            render_assertion,
            render_spec,
            run_validation_loop,
            scaffold_auth_fixture,
            scaffold_test_fixtures,
            selector_for_button,
            selector_for_field,
        )

        assert all(
            callable(f)
            for f in [
                apply_failure_fix,
                build_selectors_used,
                derive_spec_path,
                detect_fixture_status,
                extract_imports,
                flow_group,
                flow_slug,
                generate_repair_diff,
                render_assertion,
                render_spec,
                run_validation_loop,
                scaffold_auth_fixture,
                scaffold_test_fixtures,
                selector_for_button,
                selector_for_field,
            ]
        )
        assert AuthorConfig is not None
        assert AuthorResult is not None
        assert AuthorSession is not None
        assert FixtureStatus is not None
        assert RepairContext is not None
        assert ValidationResult is not None

    def test_debugger_exports(self) -> None:
        from e2e_agent.debugger import (
            DebuggerConfig,
            DebuggerResult,
            DebuggerSession,
            FixProposal,
            FlakeResult,
            IterationRecord,
            RunResult,
            classify,
            extract_signals,
            has_progressed,
            is_infinite_loop,
            observe_fix,
            propose_fix,
            run_flake_check,
        )

        assert all(
            callable(f)
            for f in [
                classify,
                extract_signals,
                has_progressed,
                is_infinite_loop,
                observe_fix,
                propose_fix,
                run_flake_check,
            ]
        )
        assert DebuggerConfig is not None
        assert DebuggerResult is not None
        assert DebuggerSession is not None
        assert FixProposal is not None
        assert FlakeResult is not None
        assert IterationRecord is not None
        assert RunResult is not None

    def test_knowledge_exports(self) -> None:
        from e2e_agent.knowledge import (
            CURRENT_SCHEMA_VERSION,
            KnowledgeStore,
            StoreBackend,
            migrate_entry,
        )

        assert isinstance(CURRENT_SCHEMA_VERSION, int)
        assert callable(migrate_entry)
        assert KnowledgeStore is not None
        assert StoreBackend is not None

    def test_indexer_exports(self) -> None:
        from e2e_agent.indexer import (
            ComponentInfo,
            EndpointInfo,
            FrameworkFingerprint,
            MonorepoInfo,
            ProjectIndex,
            RouteInfo,
            build_or_load_incremental,
            detect_framework,
            detect_monorepo,
            find_source_dir,
        )

        assert all(
            callable(f)
            for f in [
                build_or_load_incremental,
                detect_framework,
                detect_monorepo,
                find_source_dir,
            ]
        )
        assert ComponentInfo is not None
        assert EndpointInfo is not None
        assert FrameworkFingerprint is not None
        assert MonorepoInfo is not None
        assert ProjectIndex is not None
        assert RouteInfo is not None

    def test_skill_exports(self) -> None:
        from e2e_agent.skill import (
            CHAT_VISIBLE_TYPES,
            CLI_MIN_VERSION,
            SKILL_MD_TEMPLATE,
            check_cli_version,
            digest_events,
            exit_message,
            format_confirmation_prompt,
            format_for_chat,
            format_skill_report,
            is_chat_visible,
            parse_version,
        )

        assert all(
            callable(f)
            for f in [
                check_cli_version,
                digest_events,
                exit_message,
                format_confirmation_prompt,
                format_for_chat,
                format_skill_report,
                is_chat_visible,
                parse_version,
            ]
        )
        assert isinstance(CHAT_VISIBLE_TYPES, (set, frozenset, list, tuple))
        assert isinstance(CLI_MIN_VERSION, (str, tuple))
        assert isinstance(SKILL_MD_TEMPLATE, str)

    def test_cli_exports(self) -> None:
        from e2e_agent.cli import async_main, build_parser, main

        assert callable(main)
        assert callable(async_main)
        assert callable(build_parser)

    def test_runner_exports(self) -> None:
        from e2e_agent.runner import (
            ParsedResult,
            PlaywrightOutput,
            TestSuite,
            output_to_run_result,
            parse_json_report,
            register_runner_tools,
            run_spec,
            runner_parse_result,
            runner_run,
            runner_update_snapshots,
        )

        assert all(
            callable(f)
            for f in [
                output_to_run_result,
                parse_json_report,
                register_runner_tools,
                run_spec,
                runner_parse_result,
                runner_run,
                runner_update_snapshots,
            ]
        )
        assert ParsedResult is not None
        assert PlaywrightOutput is not None
        assert TestSuite is not None

    def test_existing_tests_exports(self) -> None:
        from e2e_agent.existing_tests import (
            ConventionReport,
            CoverageEntry,
            TestFileInfo,
            et_conventions,
            et_coverage,
            et_list,
            et_read,
            extract_conventions,
            list_test_files,
            load_coverage,
            read_test_file,
            register_existing_tests_tools,
        )

        assert all(
            callable(f)
            for f in [
                et_conventions,
                et_coverage,
                et_list,
                et_read,
                extract_conventions,
                list_test_files,
                load_coverage,
                read_test_file,
                register_existing_tests_tools,
            ]
        )
        assert ConventionReport is not None
        assert CoverageEntry is not None
        assert TestFileInfo is not None
