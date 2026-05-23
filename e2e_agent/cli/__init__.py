"""CLI package for the e2e-agent command-line tool (spec sections 8.2-8.8)."""

from e2e_agent.cli.main import async_main, build_parser, main

__all__ = ["async_main", "build_parser", "main"]
