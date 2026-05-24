import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { TypedJobEvent } from "../api/events";

// Mock virtualizer so items render without real DOM measurements
vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: ({ count }: { count: number }) => ({
    getVirtualItems: () =>
      Array.from({ length: count }, (_, i) => ({
        index: i,
        start: i * 36,
        size: 36,
        key: i,
      })),
    getTotalSize: () => count * 36,
    measureElement: () => {},
  }),
}));

const mockToggleExpanded = vi.fn();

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
    toggleExpanded: mockToggleExpanded,
    expandAll: vi.fn(),
    collapseAll: vi.fn(),
    clear: vi.fn(),
  }));
  return { useTimelineStore: store };
});

const BASE = {
  job_id: "j1",
  flow_id: null,
  subagent: null as null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function ev(id: string, type: string, parentId: string | null = null, extra: Record<string, unknown> = {}): TypedJobEvent {
  return {
    ...BASE,
    event_id: id,
    seq: parseInt(id.replace("e", "")),
    parent_event_id: parentId,
    type,
    ...extra,
  } as TypedJobEvent;
}

describe("EventTimeline", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders empty state", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    render(<EventTimeline events={[]} />);
    expect(screen.getByText("No events yet.")).toBeInTheDocument();
  });

  it("renders event type labels", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [ev("e1", "JobStarted"), ev("e2", "FlowStarted")];
    render(<EventTimeline events={events} />);
    expect(screen.getByText("JobStarted")).toBeInTheDocument();
    expect(screen.getByText("FlowStarted")).toBeInTheDocument();
  });

  it("renders seq numbers", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    render(<EventTimeline events={[ev("e1", "JobStarted")]} />);
    expect(screen.getByText("#1")).toBeInTheDocument();
  });

  it("renders subagent badges", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [{ ...ev("e1", "DraftStarted"), subagent: "author" as const }];
    render(<EventTimeline events={events as TypedJobEvent[]} />);
    expect(screen.getByText("author")).toBeInTheDocument();
  });

  it("shows expand toggle for parent events", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
    ];
    render(<EventTimeline events={events} />);
    const toggle = screen.getByRole("button", { name: /expand/i });
    expect(toggle).toBeInTheDocument();
  });

  it("calls toggleExpanded when expand clicked", async () => {
    const user = userEvent.setup();
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
    ];
    render(<EventTimeline events={events} />);
    await user.click(screen.getByRole("button", { name: /expand/i }));
    expect(mockToggleExpanded).toHaveBeenCalledWith("e1");
  });

  it("renders FailureCard for FailureClassified events", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FailureClassified", null, {
        top_kind: "selector_not_found",
        top_confidence: 0.9,
        total_classifications: 2,
      }),
    ];
    render(<EventTimeline events={events} />);
    expect(screen.getByText("selector_not_found")).toBeInTheDocument();
    expect(screen.getByText("90%")).toBeInTheDocument();
  });

  it("indents nested events when parent expanded", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.setState({ expandedNodes: new Set(["e1"]) });
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
    ];
    render(<EventTimeline events={events} />);
    const items = screen.getAllByRole("treeitem");
    expect(items.length).toBeGreaterThanOrEqual(2);
  });

  it("has role=tree on the list container", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    render(<EventTimeline events={[ev("e1", "JobStarted")]} />);
    expect(screen.getByRole("tree")).toBeInTheDocument();
  });

  it("items have role=treeitem", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    render(<EventTimeline events={[ev("e1", "JobStarted")]} />);
    expect(screen.getByRole("treeitem")).toBeInTheDocument();
  });

  it("ArrowDown moves focus to next item", async () => {
    const user = userEvent.setup();
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [ev("e1", "JobStarted"), ev("e2", "FlowStarted")];
    render(<EventTimeline events={events} />);
    const items = screen.getAllByRole("treeitem");
    items[0].focus();
    await user.keyboard("{ArrowDown}");
    expect(items[1]).toHaveFocus();
  });

  it("ArrowUp moves focus to previous item", async () => {
    const user = userEvent.setup();
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [ev("e1", "JobStarted"), ev("e2", "FlowStarted")];
    render(<EventTimeline events={events} />);
    const items = screen.getAllByRole("treeitem");
    items[1].focus();
    await user.keyboard("{ArrowUp}");
    expect(items[0]).toHaveFocus();
  });

  it("Enter toggles expand on parent node", async () => {
    const user = userEvent.setup();
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "JobStarted"),
      ev("e2", "FlowStarted", "e1"),
    ];
    render(<EventTimeline events={events} />);
    const items = screen.getAllByRole("treeitem");
    items[0].focus();
    await user.keyboard("{Enter}");
    expect(mockToggleExpanded).toHaveBeenCalledWith("e1");
  });
});
