"""Parse Playwright visual comparison output into structured VisualResult."""

from __future__ import annotations

import re

from e2e_agent.audit.types import VisualDiff, VisualResult

_NEW_BASELINE_RE = re.compile(r"snapshot doesn't exist at (\S+?)\.png, writing actual")
_COMPARISON_BLOCK_RE = re.compile(
    r"Screenshot comparison failed:\s*\n"
    r"\s*Expected:\s*(\S+)\s*\n"
    r"\s*Received:\s*(\S+)\s*\n"
    r"\s*Diff:\s*(\S+)\s*\n"
    r"\s*\d+ pixels \(ratio ([\d.]+) of all image pixels\)",
    re.MULTILINE,
)


def parse_visual_output(output: str) -> VisualResult:
    """Parse Playwright toHaveScreenshot output into a VisualResult."""
    diffs: list[VisualDiff] = []

    for m in _NEW_BASELINE_RE.finditer(output):
        name = m.group(1).rsplit("/", 1)[-1]
        diffs.append(
            VisualDiff(
                snapshot_name=name,
                actual_path="",
                diff_percentage=0.0,
                is_new_baseline=True,
            )
        )

    for m in _COMPARISON_BLOCK_RE.finditer(output):
        expected, actual, diff_path, ratio_str = m.groups()
        name = _extract_snapshot_name(expected)
        diff_pct = float(ratio_str) * 100.0
        diffs.append(
            VisualDiff(
                snapshot_name=name,
                expected_path=expected,
                actual_path=actual,
                diff_path=diff_path,
                diff_percentage=diff_pct,
                is_new_baseline=False,
            )
        )

    return VisualResult(diffs=diffs)


def _extract_snapshot_name(path: str) -> str:
    """Extract the snapshot name from a path like tests/__screenshots__/name.png."""
    basename = path.rsplit("/", 1)[-1]
    if basename.endswith(".png"):
        basename = basename[:-4]
    return basename
