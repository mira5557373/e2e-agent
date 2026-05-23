"""Async subprocess execution of Playwright test runner."""

from __future__ import annotations

import asyncio
import time

from e2e_agent.runner.types import PlaywrightOutput


async def run_spec(
    spec_path: str,
    *,
    project_root: str,
    timeout_s: int = 300,
    headed: bool = False,
    workers: int = 1,
) -> PlaywrightOutput:
    """Run a Playwright test spec via npx subprocess.

    Returns PlaywrightOutput with captured stdout/stderr and timing.
    Enforces timeout_s; sets timed_out=True and exit_code=124 on timeout.
    """
    cmd = [
        "npx",
        "playwright",
        "test",
        spec_path,
        "--reporter=json",
        f"--workers={workers}",
    ]
    if headed:
        cmd.append("--headed")

    start = time.monotonic()
    timed_out = False
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=project_root,
        )
        stdout_bytes, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        exit_code = proc.returncode or 0
    except TimeoutError:
        proc.kill()
        await proc.wait()
        stdout_bytes = b""
        stderr_bytes = b"Test execution timed out"
        exit_code = 124
        timed_out = True

    elapsed_ms = int((time.monotonic() - start) * 1000)
    return PlaywrightOutput(
        exit_code=exit_code,
        stdout=stdout_bytes.decode("utf-8", errors="replace"),
        stderr=stderr_bytes.decode("utf-8", errors="replace"),
        duration_ms=elapsed_ms,
        timed_out=timed_out,
    )
