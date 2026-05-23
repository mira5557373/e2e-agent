"""Structured result types for audit dimensions (spec section 6.3, 7.2)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class A11yViolation:
    rule_id: str
    impact: str
    description: str
    help_url: str = ""
    target_selectors: list[str] = field(default_factory=list)
    html_snippet: str = ""


@dataclass
class A11yResult:
    violations: list[A11yViolation] = field(default_factory=list)
    passes: int = 0
    incomplete: int = 0
    inapplicable: int = 0
    url: str = ""
    timestamp: float = 0.0

    @property
    def critical_count(self) -> int:
        return sum(1 for v in self.violations if v.impact == "critical")


@dataclass
class VisualDiff:
    snapshot_name: str
    actual_path: str
    diff_percentage: float
    expected_path: str | None = None
    diff_path: str | None = None
    is_new_baseline: bool = False


@dataclass
class VisualResult:
    diffs: list[VisualDiff] = field(default_factory=list)

    @property
    def baselines_created(self) -> int:
        return sum(1 for d in self.diffs if d.is_new_baseline)

    @property
    def regressions_found(self) -> int:
        return sum(1 for d in self.diffs if not d.is_new_baseline and d.diff_percentage > 0)


@dataclass
class LighthouseResult:
    performance_score: float | None = None
    accessibility_score: float | None = None
    best_practices_score: float | None = None
    seo_score: float | None = None
    url: str = ""


@dataclass
class AuditSummary:
    a11y: A11yResult | None = None
    visual: VisualResult | None = None
    lighthouse: LighthouseResult | None = None

    @property
    def has_findings(self) -> bool:
        if self.a11y and self.a11y.violations:
            return True
        return bool(self.visual and self.visual.regressions_found > 0)
