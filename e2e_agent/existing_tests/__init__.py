"""Existing tests: scan, read, coverage, and convention extraction."""

from e2e_agent.existing_tests.conventions import extract_conventions
from e2e_agent.existing_tests.coverage import load_coverage
from e2e_agent.existing_tests.handlers import (
    et_conventions,
    et_coverage,
    et_list,
    et_read,
    register_existing_tests_tools,
)
from e2e_agent.existing_tests.reader import read_test_file
from e2e_agent.existing_tests.scanner import list_test_files
from e2e_agent.existing_tests.types import ConventionReport, CoverageEntry, TestFileInfo

__all__ = [
    "ConventionReport",
    "CoverageEntry",
    "TestFileInfo",
    "et_conventions",
    "et_coverage",
    "et_list",
    "et_read",
    "extract_conventions",
    "list_test_files",
    "load_coverage",
    "read_test_file",
    "register_existing_tests_tools",
]
