import { render } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { axe } from "vitest-axe";

vi.mock("../stores/historyStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    frozenSeq: null,
    isPlaying: false,
    playbackSpeed: 1,
    frozenFilePath: null,
    frozenFileContent: null,
    frozenFrameUrl: null,
    frozenFrameSeq: null,
    seekTo: vi.fn(),
    play: vi.fn(),
    pause: vi.fn(),
    setSpeed: vi.fn(),
    setFrozenFile: vi.fn(),
    setFrozenFrame: vi.fn(),
    exitHistory: vi.fn(),
    advanceTo: vi.fn(),
  }));
  return { useHistoryStore: store };
});

vi.mock("../stores/timelineStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    activeTab: "live",
    subagentFilters: new Set<string>(),
    levelFilters: new Set<string>(),
    typeFilters: new Set<string>(),
    expandedNodes: new Set<string>(),
    setActiveTab: vi.fn(),
    toggleSubagent: vi.fn(),
    toggleLevel: vi.fn(),
    toggleType: vi.fn(),
    toggleExpanded: vi.fn(),
    expandAll: vi.fn(),
    collapseAll: vi.fn(),
    clear: vi.fn(),
  }));
  return { useTimelineStore: store };
});

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

describe("Accessibility (axe)", () => {
  it("ConfirmationModal is axe-clean", async () => {
    const { ConfirmationModal } = await import("../components/ConfirmationModal");
    const { container } = render(
      <ConfirmationModal
        prompt="Confirm this action?"
        options={["continue", "cancel"]}
        onSelect={vi.fn()}
      />,
    );
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("StatusLine is axe-clean", async () => {
    const { StatusLine } = await import("../components/StatusLine");
    const { container } = render(<StatusLine events={[]} />);
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("TimelineFilters is axe-clean", async () => {
    const { TimelineFilters } = await import("../components/TimelineFilters");
    const { container } = render(<TimelineFilters parentEventIds={[]} />);
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("HistoryScrubber with events is axe-clean", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [
      { event_id: "e1", seq: 1, type: "JobStarted", parent_event_id: null, job_id: "j1", flow_id: null, subagent: null, timestamp: 0, level: "info", schema_version: 1, event_version: 1 },
    ] as any;
    const { container } = render(<HistoryScrubber events={events} />);
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("ViewportSwitcher is axe-clean", async () => {
    const { ViewportSwitcher } = await import("../components/ViewportSwitcher");
    const { container } = render(
      <ViewportSwitcher active="desktop" onChange={vi.fn()} fpsLevel="high" />,
    );
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("ErrorBoundary fallback is axe-clean", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    function Boom(): React.ReactNode {
      throw new Error("test");
    }
    const { ErrorBoundary } = await import("../components/ErrorBoundary");
    const { container } = render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    );
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("ReconnectToast is axe-clean", async () => {
    const { ReconnectToast } = await import("../components/ReconnectToast");
    const { container } = render(<ReconnectToast visible={true} />);
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  it("AgentBanner is axe-clean", async () => {
    const { AgentBanner } = await import("../components/AgentBanner");
    const { container } = render(
      <AgentBanner filePath="tests/login.spec.ts" connected={true} />,
    );
    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });
});
