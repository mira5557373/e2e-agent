"""doctor command: run diagnostic checks."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass
class DoctorCheck:
    name: str
    status: Literal["pass", "fail", "warn"]
    message: str


async def check_node() -> DoctorCheck:
    try:
        proc = await asyncio.create_subprocess_exec(
            "node",
            "--version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            ver = stdout.decode().strip()
            return DoctorCheck("node", "pass", ver)
        return DoctorCheck("node", "fail", "node exited with non-zero")
    except FileNotFoundError:
        return DoctorCheck("node", "fail", "node not found in PATH")


async def check_npx() -> DoctorCheck:
    try:
        proc = await asyncio.create_subprocess_exec(
            "npx",
            "--version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            ver = stdout.decode().strip()
            return DoctorCheck("npx", "pass", ver)
        return DoctorCheck("npx", "fail", "npx exited with non-zero")
    except FileNotFoundError:
        return DoctorCheck("npx", "fail", "npx not found in PATH")


async def check_playwright() -> DoctorCheck:
    try:
        proc = await asyncio.create_subprocess_exec(
            "npx",
            "playwright",
            "--version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            ver = stdout.decode().strip()
            return DoctorCheck("playwright", "pass", ver)
        return DoctorCheck("playwright", "fail", "playwright not installed")
    except FileNotFoundError:
        return DoctorCheck("playwright", "fail", "npx not found in PATH")


def check_config(project_root: Path) -> DoctorCheck:
    cfg_path = project_root / ".e2e-agent" / "config.yaml"
    if not cfg_path.exists():
        return DoctorCheck("config", "fail", f"not found: {cfg_path}")
    try:
        from e2e_agent.config import load_config

        load_config(cfg_path)
        return DoctorCheck("config", "pass", str(cfg_path))
    except Exception as exc:
        return DoctorCheck("config", "fail", str(exc))


def check_api_key() -> DoctorCheck:
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if key:
        return DoctorCheck("api_key", "pass", "ANTHROPIC_API_KEY is set")
    return DoctorCheck("api_key", "fail", "ANTHROPIC_API_KEY not set")


def check_tool_registry() -> DoctorCheck:
    try:
        from e2e_agent.tools import ToolRegistry, register_p1_tools

        registry = ToolRegistry()
        register_p1_tools(registry)
        count = len(registry.list_all())
        return DoctorCheck("tool_registry", "pass", f"{count} tools registered")
    except Exception as exc:
        return DoctorCheck("tool_registry", "fail", f"registration failed: {exc}")


def format_checks(checks: list[DoctorCheck]) -> str:
    if not checks:
        return "  0/0 checks passed"
    lines: list[str] = []
    max_name = max(len(c.name) for c in checks)
    for c in checks:
        tag = f"[{c.status}]"
        lines.append(f"  {tag:<6} {c.name:<{max_name}}  {c.message}")
    passed = sum(1 for c in checks if c.status == "pass")
    total = len(checks)
    lines.append("")
    lines.append(f"  {passed}/{total} checks passed")
    return "\n".join(lines)


async def cmd_doctor(*, project_root: Path) -> int:
    async_results = await asyncio.gather(check_node(), check_npx(), check_playwright())
    checks: list[DoctorCheck] = list(async_results)
    checks.append(check_config(project_root))
    checks.append(check_api_key())
    checks.append(check_tool_registry())

    print(format_checks(checks))

    has_fail = any(c.status == "fail" for c in checks)
    return 0 if not has_fail else 1
